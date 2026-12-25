# Cartographie Graphe Application

- generated_at: 2026-05-03T10:23:43+00:00
- source_root: Application_Gestion_Locative
- nodes: 551
- edges: 1310
- warnings:
  - Redirect non resolu depuis dashboard.import_acemoney: rapprochement
  - Redirect non resolu depuis depenses.depense_ajouter: rapprochement
  - Redirect non resolu depuis juridique.indices_irl: revision_liste
  - Redirect non resolu depuis juridique.indices_irl: revision_manuelle
  - Redirect non resolu depuis locataires.locataire_sortie: locataire_sortie_bilan
  - url_for non resolu dans ocr.html: bien_detail
  - url_for non resolu dans ocr.html: locataire_detail

```mermaid
flowchart LR
  n1["artifact | CSV"]
  n2["artifact | DOCX"]
  n3["artifact | PDF"]
  n4["artifact | ZIP"]
  n5["blueprint | api_ia"]
  n6["blueprint | artisans"]
  n7["blueprint | baux"]
  n8["blueprint | biens"]
  n9["blueprint | communications"]
  n10["blueprint | comptabilite"]
  n11["blueprint | dashboard"]
  n12["blueprint | depenses"]
  n13["blueprint | documents"]
  n14["blueprint | edl"]
  n15["blueprint | fiscal"]
  n16["blueprint | flux"]
  n17["blueprint | gestionnaires"]
  n18["blueprint | juridique"]
  n19["blueprint | locataires"]
  n20["blueprint | locatif"]
  n21["blueprint | parametres"]
  n22["blueprint | rapprochement"]
  n23["blueprint | recherche_documents"]
  n24["blueprint | sinistres"]
  n25["blueprint | societes"]
  n26["blueprint | syndics"]
  n27["blueprint | travaux"]
  n28["endpoint | .artisans_liste"]
  n29["endpoint | .biens_liste"]
  n30["endpoint | .communications_liste"]
  n31["endpoint | .edl_detail"]
  n32["endpoint | api_ia.ia_statut"]
  n33["endpoint | artisans.artisans_ajouter"]
  n34["endpoint | artisans.artisans_intervention"]
  n35["endpoint | artisans.artisans_liste"]
  n36["endpoint | artisans.artisans_modifier"]
  n37["endpoint | artisans.artisans_supprimer"]
  n38["endpoint | baux.acte_reconduction_tacite_apercu"]
  n39["endpoint | baux.acte_reconduction_tacite_enregistrer"]
  n40["endpoint | baux.acte_reconduction_tacite_telecharger"]
  n41["endpoint | baux.bail_apercu"]
  n42["endpoint | baux.bail_archiver"]
  n43["endpoint | baux.bail_modifier"]
  n44["endpoint | baux.bail_renouveler"]
  n45["endpoint | baux.bail_signer"]
  n46["endpoint | baux.bail_supprimer"]
  n47["endpoint | baux.bail_telecharger"]
  n48["endpoint | baux.bail_upload_fichier"]
  n49["endpoint | baux.bail_voir_fichier"]
  n50["endpoint | baux.baux_apercu_ephemere"]
  n51["endpoint | baux.baux_enregistrer_brouillon"]
  n52["endpoint | baux.baux_generer"]
  n53["endpoint | baux.baux_global"]
  n54["endpoint | baux.baux_importer"]
  n55["endpoint | baux.baux_liste"]
  n56["endpoint | baux.baux_telecharger_ephemere"]
  n57["endpoint | biens.bien_amortissement"]
  n58["endpoint | biens.bien_amortissement_init"]
  n59["endpoint | biens.bien_checklist_documents"]
  n60["endpoint | biens.bien_entretien"]
  n61["endpoint | biens.bien_entretien_ajouter"]
  n62["endpoint | biens.bien_entretien_fait"]
  n63["endpoint | biens.bien_entretien_supprimer"]
  n64["endpoint | biens.bien_exporter_dossier"]
  n65["endpoint | biens.bien_historique"]
  n66["endpoint | biens.bien_photo_afficher"]
  n67["endpoint | biens.bien_photo_modifier"]
  n68["endpoint | biens.bien_photo_supprimer"]
  n69["endpoint | biens.bien_photos"]
  n70["endpoint | biens.bien_photos_upload"]
  n71["endpoint | biens.bien_timeline"]
  n72["endpoint | biens.biens_ajouter"]
  n73["endpoint | biens.biens_liste"]
  n74["endpoint | biens.biens_modifier"]
  n75["endpoint | biens.biens_supprimer"]
  n76["endpoint | communications.communication_ajouter"]
  n77["endpoint | communications.communication_supprimer"]
  n78["endpoint | communications.communications_liste"]
  n79["endpoint | comptabilite.alertes"]
  n80["endpoint | comptabilite.alias_rapprochement_regul_pluriel"]
  n81["endpoint | comptabilite.categories_comptables_lecture"]
  n82["endpoint | comptabilite.cockpit_appliquer_suggestion_releve_bancaire"]
  n83["endpoint | comptabilite.cockpit_pre_comptabilite"]
  n84["endpoint | comptabilite.cockpit_pre_comptabilite_hub"]
  n85["endpoint | comptabilite.cockpit_rattacher_releve_bancaire"]
  n86["endpoint | comptabilite.comptabilite_controle_export_csv"]
  n87["endpoint | comptabilite.comptabilite_controle_vue"]
  n88["endpoint | comptabilite.dashboard"]
  n89["endpoint | comptabilite.rapprochement_generique_creer"]
  n90["endpoint | comptabilite.rapprochement_generique_proposer"]
  n91["endpoint | comptabilite.rapprochement_generique_supprimer"]
  n92["endpoint | comptabilite.rapprochement_generique_vue"]
  n93["endpoint | comptabilite.rapprochements_liste"]
  n94["endpoint | comptabilite.socle_comptes_exercices"]
  n95["endpoint | comptabilite.socle_initialiser_2026"]
  n96["endpoint | comptabilite.socle_modifier_exercice"]
  n97["endpoint | comptabilite.vue_bien"]
  n98["endpoint | comptabilite.vue_bien_hub"]
  n99["endpoint | comptabilite.vue_entite"]
  n100["endpoint | comptabilite.vue_entite_hub"]
  n101["endpoint | dashboard.alertes_echeancier"]
  n102["endpoint | dashboard.alertes_page"]
  n103["endpoint | dashboard.echeances"]
  n104["endpoint | dashboard.export_excel"]
  n105["endpoint | dashboard.export_page"]
  n106["endpoint | dashboard.import_acemoney"]
  n107["endpoint | dashboard.import_excel"]
  n108["endpoint | dashboard.import_qif"]
  n109["endpoint | dashboard.import_template"]
  n110["endpoint | dashboard.index"]
  n111["endpoint | dashboard.recherche"]
  n112["endpoint | dashboard.tresorerie"]
  n113["endpoint | depenses.depense_ajouter"]
  n114["endpoint | depenses.depense_modifier"]
  n115["endpoint | depenses.depense_supprimer"]
  n116["endpoint | depenses.depenses_liste"]
  n117["endpoint | documents.documents_ajouter"]
  n118["endpoint | documents.documents_analyser_gemma"]
  n119["endpoint | documents.documents_apercu_niveau3"]
  n120["endpoint | documents.documents_archivage"]
  n121["endpoint | documents.documents_archiver_multiple"]
  n122["endpoint | documents.documents_archiver_prudent"]
  n123["endpoint | documents.documents_definir_annee"]
  n124["endpoint | documents.documents_delier_locataire"]
  n125["endpoint | documents.documents_desarchiver"]
  n126["endpoint | documents.documents_desarchiver_prudent"]
  n127["endpoint | documents.documents_importer_analyser"]
  n128["endpoint | documents.documents_importer_formulaire"]
  n129["endpoint | documents.documents_importer_preview"]
  n130["endpoint | documents.documents_importer_preview_fichier"]
  n131["endpoint | documents.documents_importer_sauvegarder"]
  n132["endpoint | documents.documents_liste"]
  n133["endpoint | documents.documents_modifier"]
  n134["endpoint | documents.documents_rattacher_locataire"]
  n135["endpoint | documents.documents_sans_date"]
  n136["endpoint | documents.documents_supprimer"]
  n137["endpoint | documents.documents_telecharger"]
  n138["endpoint | documents.documents_telecharger_niveau3"]
  n139["endpoint | edl.edl_comparer"]
  n140["endpoint | edl.edl_detail"]
  n141["endpoint | edl.edl_liste"]
  n142["endpoint | edl.edl_nouveau"]
  n143["endpoint | edl.edl_valider"]
  n144["endpoint | edl.telecharger_document_edl"]
  n145["endpoint | fiscal.fiscal_2072"]
  n146["endpoint | fiscal.fiscal_2072_attestation"]
  n147["endpoint | fiscal.fiscal_2072_choix"]
  n148["endpoint | fiscal.fiscal_consolidee"]
  n149["endpoint | fiscal.fiscal_export"]
  n150["endpoint | fiscal.fiscal_hub"]
  n151["endpoint | fiscal.fiscal_preparation"]
  n152["endpoint | fiscal.fiscal_preparation_export"]
  n153["endpoint | fiscal.fiscal_synthese"]
  n154["endpoint | fiscal.rentabilite_liste"]
  n155["endpoint | flux.flux_ajouter"]
  n156["endpoint | flux.flux_derapprocher"]
  n157["endpoint | flux.flux_enregistrer_paiement"]
  n158["endpoint | flux.flux_generer"]
  n159["endpoint | flux.flux_liste"]
  n160["endpoint | flux.flux_marquer_paye"]
  n161["endpoint | flux.flux_modifier"]
  n162["endpoint | flux.flux_supprimer"]
  n163["endpoint | flux.gestion_deleguee_synthese"]
  n164["endpoint | flux.quittance_apercu"]
  n165["endpoint | flux.quittance_envoyer"]
  n166["endpoint | flux.quittance_importee_fichier"]
  n167["endpoint | flux.quittance_importee_form"]
  n168["endpoint | flux.quittance_importee_supprimer"]
  n169["endpoint | flux.quittance_pdf"]
  n170["endpoint | flux.quittance_trimestrielle"]
  n171["endpoint | flux.quittance_trimestrielle_pdf"]
  n172["endpoint | flux.quittances_envoyer_mois"]
  n173["endpoint | flux.quittances_liste"]
  n174["endpoint | flux.supprimer_document_flux"]
  n175["endpoint | flux.telecharger_document_flux"]
  n176["endpoint | flux.versement_gestionnaire_modifier"]
  n177["endpoint | flux.versement_gestionnaire_nouveau"]
  n178["endpoint | flux.versement_gestionnaire_supprimer"]
  n179["endpoint | gestionnaires.biens_gestionnaires_delier"]
  n180["endpoint | gestionnaires.biens_gestionnaires_lier"]
  n181["endpoint | gestionnaires.gestionnaire_ajouter"]
  n182["endpoint | gestionnaires.gestionnaire_detail"]
  n183["endpoint | gestionnaires.gestionnaires_ajouter"]
  n184["endpoint | gestionnaires.gestionnaires_liste"]
  n185["endpoint | gestionnaires.gestionnaires_modifier"]
  n186["endpoint | gestionnaires.gestionnaires_supprimer"]
  n187["endpoint | juridique.indices_hub"]
  n188["endpoint | juridique.indices_irl"]
  n189["endpoint | juridique.indices_liste"]
  n190["endpoint | juridique.rss_alerte_marquer_traite"]
  n191["endpoint | juridique.texte_juridique_abroger"]
  n192["endpoint | juridique.texte_juridique_ajouter"]
  n193["endpoint | juridique.texte_juridique_consulter_api"]
  n194["endpoint | juridique.texte_juridique_marquer_traite"]
  n195["endpoint | juridique.texte_juridique_marquer_verifie_mensuel"]
  n196["endpoint | juridique.texte_juridique_modifier"]
  n197["endpoint | juridique.texte_juridique_supprimer"]
  n198["endpoint | juridique.textes_juridiques_initialiser"]
  n199["endpoint | juridique.textes_juridiques_liste"]
  n200["endpoint | juridique.textes_juridiques_verifier"]
  n201["endpoint | locataires.locataire_dossier_legal"]
  n202["endpoint | locataires.locataire_sortie"]
  n203["endpoint | locataires.locataire_sortie_bilan"]
  n204["endpoint | locataires.locataire_sortie_bilan_pdf"]
  n205["endpoint | locataires.locataires_ajouter"]
  n206["endpoint | locataires.locataires_liste"]
  n207["endpoint | locataires.locataires_modifier"]
  n208["endpoint | locataires.locataires_supprimer"]
  n209["endpoint | locataires.telecharger_document_locataire"]
  n210["endpoint | locatif.alertes_bail"]
  n211["endpoint | locatif.alertes_bail_desactiver"]
  n212["endpoint | locatif.alertes_bail_email"]
  n213["endpoint | locatif.avis_apercu"]
  n214["endpoint | locatif.avis_envoyer_email"]
  n215["endpoint | locatif.avis_envoyer_mois"]
  n216["endpoint | locatif.avis_liste"]
  n217["endpoint | locatif.avis_pdf"]
  n218["endpoint | locatif.conge_detail"]
  n219["endpoint | locatif.conge_toggle_checklist"]
  n220["endpoint | locatif.conges_liste"]
  n221["endpoint | locatif.contentieux_ajouter_action"]
  n222["endpoint | locatif.contentieux_clore"]
  n223["endpoint | locatif.contentieux_detail"]
  n224["endpoint | locatif.contentieux_escalader"]
  n225["endpoint | locatif.contentieux_liste"]
  n226["endpoint | locatif.dg_lettre_restitution"]
  n227["endpoint | locatif.dg_lettre_restitution_pdf"]
  n228["endpoint | locatif.dg_liste"]
  n229["endpoint | locatif.dg_restitution"]
  n230["endpoint | locatif.dg_restitution_apercu"]
  n231["endpoint | locatif.dg_restitution_pdf"]
  n232["endpoint | locatif.gestionnaire_regularisations"]
  n233["endpoint | locatif.indice_commercial_ajouter"]
  n234["endpoint | locatif.indice_commercial_supprimer"]
  n235["endpoint | locatif.indices_commerciaux_liste"]
  n236["endpoint | locatif.locataire_detail"]
  n237["endpoint | locatif.ouvrir_contentieux_route"]
  n238["endpoint | locatif.rapport_mensuel_pdf"]
  n239["endpoint | locatif.rapports_liste"]
  n240["endpoint | locatif.regularisation_ajouter"]
  n241["endpoint | locatif.regularisation_auto_fill_tiers"]
  n242["endpoint | locatif.regularisation_charges_auto"]
  n243["endpoint | locatif.regularisation_decompte_pdf"]
  n244["endpoint | locatif.regularisation_gemma_analyser"]
  n245["endpoint | locatif.regularisation_guide"]
  n246["endpoint | locatif.regularisation_liste"]
  n247["endpoint | locatif.regularisation_notice"]
  n248["endpoint | locatif.regularisation_rapprochement"]
  n249["endpoint | locatif.regularisation_rapprochement_creer"]
  n250["endpoint | locatif.regularisation_rapprochement_ignorer"]
  n251["endpoint | locatif.regularisation_rapprochement_proposer"]
  n252["endpoint | locatif.regularisation_rapprochement_recalculer"]
  n253["endpoint | locatif.regularisation_rapprochement_supprimer"]
  n254["endpoint | locatif.regularisation_rapprochement_valider"]
  n255["endpoint | locatif.regularisation_supprimer"]
  n256["endpoint | locatif.relance_apercu"]
  n257["endpoint | locatif.relance_email"]
  n258["endpoint | locatif.relance_pdf"]
  n259["endpoint | locatif.relances_liste"]
  n260["endpoint | locatif.renouvellement_appliquer"]
  n261["endpoint | locatif.renouvellement_appliquer_tous"]
  n262["endpoint | locatif.renouvellement_baux"]
  n263["endpoint | locatif.revision_appliquer_new"]
  n264["endpoint | locatif.revision_appliquer_tous"]
  n265["endpoint | locatif.revision_lettre_apercu"]
  n266["endpoint | locatif.revision_lettre_pdf"]
  n267["endpoint | locatif.revision_liste"]
  n268["endpoint | locatif.revision_manuelle"]
  n269["endpoint | locatif.syndic_regularisations"]
  n270["endpoint | parametres.archives_liste"]
  n271["endpoint | parametres.archives_restaurer"]
  n272["endpoint | parametres.backup"]
  n273["endpoint | parametres.backup_telecharger"]
  n274["endpoint | parametres.cartographie_graphe"]
  n275["endpoint | parametres.controle_bascule"]
  n276["endpoint | parametres.journal_audit_page"]
  n277["endpoint | parametres.journal_purger"]
  n278["endpoint | parametres.modeles_email_liste"]
  n279["endpoint | parametres.modeles_email_modifier"]
  n280["endpoint | parametres.modeles_email_reinitialiser"]
  n281["endpoint | parametres.ocr_analyser"]
  n282["endpoint | parametres.parametres_api_legifrance"]
  n283["endpoint | parametres.parametres_gemma"]
  n284["endpoint | parametres.parametres_hub"]
  n285["endpoint | parametres.parametres_smtp"]
  n286["endpoint | parametres.saisie_guidee"]
  n287["endpoint | rapprochement.rapprochement"]
  n288["endpoint | rapprochement.rapprochement_matcher"]
  n289["endpoint | rapprochement.rapprochement_suggestions"]
  n290["endpoint | rapprochement.rapprochement_supprimer"]
  n291["endpoint | rapprochement.rapprochement_upload"]
  n292["endpoint | recherche_documents.recherche_documents"]
  n293["endpoint | sinistres.sinistres_ajouter"]
  n294["endpoint | sinistres.sinistres_liste"]
  n295["endpoint | sinistres.sinistres_modifier"]
  n296["endpoint | sinistres.sinistres_supprimer"]
  n297["endpoint | societes.societes_ajouter"]
  n298["endpoint | societes.societes_associe_enregistrer"]
  n299["endpoint | societes.societes_associe_supprimer"]
  n300["endpoint | societes.societes_liste"]
  n301["endpoint | societes.societes_modifier"]
  n302["endpoint | societes.societes_supprimer"]
  n303["endpoint | static"]
  n304["endpoint | syndics.biens_syndics_delier"]
  n305["endpoint | syndics.biens_syndics_lier"]
  n306["endpoint | syndics.syndic_detail"]
  n307["endpoint | syndics.syndics_ajouter"]
  n308["endpoint | syndics.syndics_liste"]
  n309["endpoint | syndics.syndics_modifier"]
  n310["endpoint | syndics.syndics_supprimer"]
  n311["endpoint | travaux.travaux_ajouter"]
  n312["endpoint | travaux.travaux_liste"]
  n313["endpoint | travaux.travaux_modifier"]
  n314["endpoint | travaux.travaux_supprimer"]
  n315["service | ocr_service"]
  n316["service | pdf_service"]
  n317["service | services.alimentation_pre_comptabilite"]
  n318["service | services.bootstrap_ollama"]
  n319["service | services.cache_ia"]
  n320["service | services.cartographie_graphe"]
  n321["service | services.checklist_documents"]
  n322["service | services.cockpit_pre_comptabilite"]
  n323["service | services.comptabilite_alertes"]
  n324["service | services.comptabilite_categorisation"]
  n325["service | services.comptabilite_controle"]
  n326["service | services.comptes_exercices"]
  n327["service | services.controle_bascule"]
  n328["service | services.controle_relationnel_documents"]
  n329["service | services.detection_ecarts"]
  n330["service | services.dossier_legal"]
  n331["service | services.export_dossier"]
  n332["service | services.garde_fou_db"]
  n333["service | services.gemma_client"]
  n334["service | services.gemma_import_client"]
  n335["service | services.gestion_deleguee_synthese"]
  n336["service | services.ocr_cascade"]
  n337["service | services.paddleocr_client"]
  n338["service | services.preparation_fiscale_assistee"]
  n339["service | services.qif_import"]
  n340["service | services.rapprochement_engine"]
  n341["service | services.rapprochement_propositions"]
  n342["service | services.regles_pre_comptabilite"]
  n343["service | services.saisie_guidee"]
  n344["service | services.scan_detector"]
  n345["table | actions_contentieux"]
  n346["table | amortissements"]
  n347["table | artisans"]
  n348["table | associes"]
  n349["table | baux"]
  n350["table | bien_gestionnaires"]
  n351["table | bien_syndics"]
  n352["table | biens"]
  n353["table | cache_extraction_ia"]
  n354["table | categories_comptables"]
  n355["table | checklist_conge"]
  n356["table | communications"]
  n357["table | comptes_bancaires"]
  n358["table | contentieux"]
  n359["table | depenses"]
  n360["table | document_biens"]
  n361["table | document_locataires"]
  n362["table | documents"]
  n363["table | documents_flux"]
  n364["table | documents_locataire"]
  n365["table | documents_obligatoires_par_usage"]
  n366["table | edl_elements"]
  n367["table | edl_pieces"]
  n368["table | entretien_bien"]
  n369["table | etats_lieux"]
  n370["table | exercices_comptables"]
  n371["table | flux_financiers"]
  n372["table | flux_paiements_details"]
  n373["table | gemma_corrections_historique"]
  n374["table | gestionnaires"]
  n375["table | historique_occupation"]
  n376["table | historique_revisions"]
  n377["table | indices_ilc_ilat"]
  n378["table | indices_irl"]
  n379["table | journal_audit"]
  n380["table | locataires"]
  n381["table | modeles_courrier"]
  n382["table | modeles_email"]
  n383["table | parametres"]
  n384["table | photos_bien"]
  n385["table | quittances_importees"]
  n386["table | rapprochements"]
  n387["table | regles_pre_comptabilite"]
  n388["table | regularisation_lignes"]
  n389["table | regularisations_charges"]
  n390["table | releve_bancaire"]
  n391["table | restitutions_dg"]
  n392["table | restitutions_dg_new"]
  n393["table | rss_alertes"]
  n394["table | sinistres"]
  n395["table | societes"]
  n396["table | syndics"]
  n397["table | textes_juridiques"]
  n398["table | travaux"]
  n399["table | versements_gestionnaire"]
  n400["template | 404.html"]
  n401["template | 500.html"]
  n402["template | _alertes_bien_tab.html"]
  n403["template | _bandeau_ia_statut.html"]
  n404["template | _controle_relationnel_documents.html"]
  n405["template | _documents_niveau3_tab.html"]
  n406["template | _documents_widget.html"]
  n407["template | _export_dossier_synthese_pdf.html"]
  n408["template | _pagination.html"]
  n409["template | _qr_footer.html"]
  n410["template | _recherche.html"]
  n411["template | acte_reconduction_tacite_apercu.html"]
  n412["template | alertes.html"]
  n413["template | alertes_bail.html"]
  n414["template | archives.html"]
  n415["template | artisans_form.html"]
  n416["template | artisans_liste.html"]
  n417["template | avis_apercu.html"]
  n418["template | avis_envoyer_mois.html"]
  n419["template | avis_liste.html"]
  n420["template | backup.html"]
  n421["template | bail_apercu.html"]
  n422["template | bail_import_form.html"]
  n423["template | bail_modifier_brouillon.html"]
  n424["template | bail_renouveler.html"]
  n425["template | base.html"]
  n426["template | baux_global.html"]
  n427["template | baux_liste.html"]
  n428["template | bien_amortissement.html"]
  n429["template | bien_checklist_documents.html"]
  n430["template | bien_entretien.html"]
  n431["template | bien_historique.html"]
  n432["template | bien_photos.html"]
  n433["template | biens_form.html"]
  n434["template | biens_liste.html"]
  n435["template | biens_timeline.html"]
  n436["template | cartographie_graphe.html"]
  n437["template | categories_comptables.html"]
  n438["template | communication_form.html"]
  n439["template | communications_liste.html"]
  n440["template | comptabilite_alertes.html"]
  n441["template | comptabilite_bien.html"]
  n442["template | comptabilite_bien_hub.html"]
  n443["template | comptabilite_cockpit.html"]
  n444["template | comptabilite_controle.html"]
  n445["template | comptabilite_dashboard.html"]
  n446["template | comptabilite_entite_hub.html"]
  n447["template | comptabilite_rapprochements_liste.html"]
  n448["template | comptabilite_socle.html"]
  n449["template | conge_detail.html"]
  n450["template | conges_liste.html"]
  n451["template | contentieux_detail.html"]
  n452["template | contentieux_liste.html"]
  n453["template | controle_bascule.html"]
  n454["template | depense_form.html"]
  n455["template | depenses_liste.html"]
  n456["template | dg_lettre_restitution.html"]
  n457["template | dg_liste.html"]
  n458["template | dg_restitution_apercu.html"]
  n459["template | dg_restitution_form.html"]
  n460["template | documents_archivage.html"]
  n461["template | documents_form.html"]
  n462["template | documents_import_formulaire.html"]
  n463["template | documents_import_preview.html"]
  n464["template | documents_liste.html"]
  n465["template | documents_sans_date.html"]
  n466["template | echeances.html"]
  n467["template | echeancier.html"]
  n468["template | edl_comparaison.html"]
  n469["template | edl_detail.html"]
  n470["template | edl_liste.html"]
  n471["template | edl_nouveau.html"]
  n472["template | export.html"]
  n473["template | fiscal_2072.html"]
  n474["template | fiscal_2072_attestation.html"]
  n475["template | fiscal_2072_choix.html"]
  n476["template | fiscal_consolidee.html"]
  n477["template | fiscal_hub.html"]
  n478["template | fiscal_preparation.html"]
  n479["template | fiscal_synthese.html"]
  n480["template | flux_form.html"]
  n481["template | flux_generer.html"]
  n482["template | flux_liste.html"]
  n483["template | flux_paiement.html"]
  n484["template | gestion_deleguee_synthese.html"]
  n485["template | gestionnaire_detail.html"]
  n486["template | gestionnaires_form.html"]
  n487["template | gestionnaires_liste.html"]
  n488["template | import.html"]
  n489["template | index.html"]
  n490["template | indices_commerciaux.html"]
  n491["template | indices_hub.html"]
  n492["template | indices_irl.html"]
  n493["template | journal_audit.html"]
  n494["template | locataire_dossier_legal.html"]
  n495["template | locataire_sortie.html"]
  n496["template | locataire_sortie_bilan.html"]
  n497["template | locataire_sortie_bilan_pdf.html"]
  n498["template | locataires_form.html"]
  n499["template | locataires_liste.html"]
  n500["template | modeles_email_form.html"]
  n501["template | modeles_email_liste.html"]
  n502["template | ocr.html"]
  n503["template | parametres_api_legifrance.html"]
  n504["template | parametres_gemma.html"]
  n505["template | parametres_hub.html"]
  n506["template | parametres_smtp.html"]
  n507["template | quittance_apercu.html"]
  n508["template | quittance_envoyer.html"]
  n509["template | quittance_importee_form.html"]
  n510["template | quittance_pdf.html"]
  n511["template | quittance_trimestrielle.html"]
  n512["template | quittances_envoyer_mois.html"]
  n513["template | quittances_liste.html"]
  n514["template | rapport_mensuel_pdf.html"]
  n515["template | rapports.html"]
  n516["template | rapprochement.html"]
  n517["template | rapprochement_generique.html"]
  n518["template | recherche.html"]
  n519["template | recherche_documents.html"]
  n520["template | regularisation_decompte_locataire_pdf.html"]
  n521["template | regularisation_form.html"]
  n522["template | regularisation_guide.html"]
  n523["template | regularisation_liste.html"]
  n524["template | regularisation_notice.html"]
  n525["template | regularisation_rapprochement.html"]
  n526["template | relance_apercu.html"]
  n527["template | relance_pdf.html"]
  n528["template | relances_liste.html"]
  n529["template | renouvellement_baux.html"]
  n530["template | rentabilite_liste.html"]
  n531["template | revision_appliquer_tous.html"]
  n532["template | revision_historique.html"]
  n533["template | revision_lettre.html"]
  n534["template | revision_liste.html"]
  n535["template | revision_manuelle.html"]
  n536["template | saisie_guidee.html"]
  n537["template | sinistres_form.html"]
  n538["template | sinistres_liste.html"]
  n539["template | societes_form.html"]
  n540["template | societes_liste.html"]
  n541["template | syndic_detail.html"]
  n542["template | syndics_form.html"]
  n543["template | syndics_liste.html"]
  n544["template | texte_juridique_detail.html"]
  n545["template | texte_juridique_form.html"]
  n546["template | textes_juridiques_liste.html"]
  n547["template | travaux_form.html"]
  n548["template | travaux_liste.html"]
  n549["template | tresorerie.html"]
  n550["template | verifier_document.html"]
  n551["template | versement_gestionnaire_form.html"]
  n5 -->|expose| n32
  n6 -->|expose| n33
  n6 -->|expose| n34
  n6 -->|expose| n35
  n6 -->|expose| n36
  n6 -->|expose| n37
  n7 -->|expose| n38
  n7 -->|expose| n39
  n7 -->|expose| n40
  n7 -->|expose| n41
  n7 -->|expose| n42
  n7 -->|expose| n43
  n7 -->|expose| n44
  n7 -->|expose| n45
  n7 -->|expose| n46
  n7 -->|expose| n47
  n7 -->|expose| n48
  n7 -->|expose| n49
  n7 -->|expose| n50
  n7 -->|expose| n51
  n7 -->|expose| n52
  n7 -->|expose| n53
  n7 -->|expose| n54
  n7 -->|expose| n55
  n7 -->|expose| n56
  n8 -->|expose| n57
  n8 -->|expose| n58
  n8 -->|expose| n59
  n8 -->|expose| n60
  n8 -->|expose| n61
  n8 -->|expose| n62
  n8 -->|expose| n63
  n8 -->|expose| n64
  n8 -->|expose| n65
  n8 -->|expose| n66
  n8 -->|expose| n67
  n8 -->|expose| n68
  n8 -->|expose| n69
  n8 -->|expose| n70
  n8 -->|expose| n71
  n8 -->|expose| n72
  n8 -->|expose| n73
  n8 -->|expose| n74
  n8 -->|expose| n75
  n9 -->|expose| n76
  n9 -->|expose| n77
  n9 -->|expose| n78
  n10 -->|expose| n79
  n10 -->|expose| n80
  n10 -->|expose| n81
  n10 -->|expose| n82
  n10 -->|expose| n83
  n10 -->|expose| n84
  n10 -->|expose| n85
  n10 -->|expose| n86
  n10 -->|expose| n87
  n10 -->|expose| n88
  n10 -->|expose| n89
  n10 -->|expose| n90
  n10 -->|expose| n91
  n10 -->|expose| n92
  n10 -->|expose| n93
  n10 -->|expose| n94
  n10 -->|expose| n95
  n10 -->|expose| n96
  n10 -->|expose| n97
  n10 -->|expose| n98
  n10 -->|expose| n99
  n10 -->|expose| n100
  n11 -->|expose| n101
  n11 -->|expose| n102
  n11 -->|expose| n103
  n11 -->|expose| n104
  n11 -->|expose| n105
  n11 -->|expose| n106
  n11 -->|expose| n107
  n11 -->|expose| n108
  n11 -->|expose| n109
  n11 -->|expose| n110
  n11 -->|expose| n111
  n11 -->|expose| n112
  n12 -->|expose| n113
  n12 -->|expose| n114
  n12 -->|expose| n115
  n12 -->|expose| n116
  n13 -->|expose| n117
  n13 -->|expose| n118
  n13 -->|expose| n119
  n13 -->|expose| n120
  n13 -->|expose| n121
  n13 -->|expose| n122
  n13 -->|expose| n123
  n13 -->|expose| n124
  n13 -->|expose| n125
  n13 -->|expose| n126
  n13 -->|expose| n127
  n13 -->|expose| n128
  n13 -->|expose| n129
  n13 -->|expose| n130
  n13 -->|expose| n131
  n13 -->|expose| n132
  n13 -->|expose| n133
  n13 -->|expose| n134
  n13 -->|expose| n135
  n13 -->|expose| n136
  n13 -->|expose| n137
  n13 -->|expose| n138
  n14 -->|expose| n139
  n14 -->|expose| n140
  n14 -->|expose| n141
  n14 -->|expose| n142
  n14 -->|expose| n143
  n14 -->|expose| n144
  n15 -->|expose| n145
  n15 -->|expose| n146
  n15 -->|expose| n147
  n15 -->|expose| n148
  n15 -->|expose| n149
  n15 -->|expose| n150
  n15 -->|expose| n151
  n15 -->|expose| n152
  n15 -->|expose| n153
  n15 -->|expose| n154
  n16 -->|expose| n155
  n16 -->|expose| n156
  n16 -->|expose| n157
  n16 -->|expose| n158
  n16 -->|expose| n159
  n16 -->|expose| n160
  n16 -->|expose| n161
  n16 -->|expose| n162
  n16 -->|expose| n163
  n16 -->|expose| n164
  n16 -->|expose| n165
  n16 -->|expose| n166
  n16 -->|expose| n167
  n16 -->|expose| n168
  n16 -->|expose| n169
  n16 -->|expose| n170
  n16 -->|expose| n171
  n16 -->|expose| n172
  n16 -->|expose| n173
  n16 -->|expose| n174
  n16 -->|expose| n175
  n16 -->|expose| n176
  n16 -->|expose| n177
  n16 -->|expose| n178
  n17 -->|expose| n179
  n17 -->|expose| n180
  n17 -->|expose| n182
  n17 -->|expose| n183
  n17 -->|expose| n184
  n17 -->|expose| n185
  n17 -->|expose| n186
  n18 -->|expose| n187
  n18 -->|expose| n188
  n18 -->|expose| n189
  n18 -->|expose| n190
  n18 -->|expose| n191
  n18 -->|expose| n192
  n18 -->|expose| n193
  n18 -->|expose| n194
  n18 -->|expose| n195
  n18 -->|expose| n196
  n18 -->|expose| n197
  n18 -->|expose| n198
  n18 -->|expose| n199
  n18 -->|expose| n200
  n19 -->|expose| n201
  n19 -->|expose| n202
  n19 -->|expose| n203
  n19 -->|expose| n204
  n19 -->|expose| n205
  n19 -->|expose| n206
  n19 -->|expose| n207
  n19 -->|expose| n208
  n19 -->|expose| n209
  n20 -->|expose| n210
  n20 -->|expose| n211
  n20 -->|expose| n212
  n20 -->|expose| n213
  n20 -->|expose| n214
  n20 -->|expose| n215
  n20 -->|expose| n216
  n20 -->|expose| n217
  n20 -->|expose| n218
  n20 -->|expose| n219
  n20 -->|expose| n220
  n20 -->|expose| n221
  n20 -->|expose| n222
  n20 -->|expose| n223
  n20 -->|expose| n224
  n20 -->|expose| n225
  n20 -->|expose| n226
  n20 -->|expose| n227
  n20 -->|expose| n228
  n20 -->|expose| n229
  n20 -->|expose| n230
  n20 -->|expose| n231
  n20 -->|expose| n232
  n20 -->|expose| n233
  n20 -->|expose| n234
  n20 -->|expose| n235
  n20 -->|expose| n237
  n20 -->|expose| n238
  n20 -->|expose| n239
  n20 -->|expose| n240
  n20 -->|expose| n241
  n20 -->|expose| n242
  n20 -->|expose| n243
  n20 -->|expose| n244
  n20 -->|expose| n245
  n20 -->|expose| n246
  n20 -->|expose| n247
  n20 -->|expose| n248
  n20 -->|expose| n249
  n20 -->|expose| n250
  n20 -->|expose| n251
  n20 -->|expose| n252
  n20 -->|expose| n253
  n20 -->|expose| n254
  n20 -->|expose| n255
  n20 -->|expose| n256
  n20 -->|expose| n257
  n20 -->|expose| n258
  n20 -->|expose| n259
  n20 -->|expose| n260
  n20 -->|expose| n261
  n20 -->|expose| n262
  n20 -->|expose| n263
  n20 -->|expose| n264
  n20 -->|expose| n265
  n20 -->|expose| n266
  n20 -->|expose| n267
  n20 -->|expose| n268
  n20 -->|expose| n269
  n21 -->|expose| n270
  n21 -->|expose| n271
  n21 -->|expose| n272
  n21 -->|expose| n273
  n21 -->|expose| n274
  n21 -->|expose| n275
  n21 -->|expose| n276
  n21 -->|expose| n277
  n21 -->|expose| n278
  n21 -->|expose| n279
  n21 -->|expose| n280
  n21 -->|expose| n281
  n21 -->|expose| n282
  n21 -->|expose| n283
  n21 -->|expose| n284
  n21 -->|expose| n285
  n21 -->|expose| n286
  n22 -->|expose| n287
  n22 -->|expose| n288
  n22 -->|expose| n289
  n22 -->|expose| n290
  n22 -->|expose| n291
  n23 -->|expose| n292
  n24 -->|expose| n293
  n24 -->|expose| n294
  n24 -->|expose| n295
  n24 -->|expose| n296
  n25 -->|expose| n297
  n25 -->|expose| n298
  n25 -->|expose| n299
  n25 -->|expose| n300
  n25 -->|expose| n301
  n25 -->|expose| n302
  n26 -->|expose| n304
  n26 -->|expose| n305
  n26 -->|expose| n306
  n26 -->|expose| n307
  n26 -->|expose| n308
  n26 -->|expose| n309
  n26 -->|expose| n310
  n27 -->|expose| n311
  n27 -->|expose| n312
  n27 -->|expose| n313
  n27 -->|expose| n314
  n33 -->|redirect| n28
  n33 -->|render_template| n415
  n34 -->|redirect| n28
  n35 -->|render_template| n416
  n36 -->|redirect| n28
  n36 -->|render_template| n415
  n37 -->|redirect| n28
  n38 -->|redirect| n207
  n38 -->|render_template| n411
  n39 -->|redirect| n207
  n40 -->|redirect| n207
  n41 -->|render_template| n421
  n42 -->|redirect| n55
  n43 -->|redirect| n55
  n43 -->|render_template| n423
  n44 -->|redirect| n55
  n44 -->|render_template| n424
  n45 -->|redirect| n55
  n46 -->|redirect| n55
  n47 -->|redirect| n110
  n48 -->|redirect| n55
  n49 -->|redirect| n55
  n50 -->|render_template| n421
  n51 -->|redirect| n55
  n52 -->|redirect| n55
  n53 -->|render_template| n426
  n54 -->|redirect| n55
  n54 -->|render_template| n422
  n55 -->|render_template| n427
  n57 -->|render_template| n428
  n58 -->|redirect| n57
  n59 -->|render_template| n429
  n60 -->|render_template| n430
  n61 -->|redirect| n60
  n62 -->|redirect| n29
  n62 -->|redirect| n60
  n63 -->|redirect| n29
  n63 -->|redirect| n60
  n64 -->|redirect| n74
  n65 -->|render_template| n431
  n67 -->|redirect| n69
  n68 -->|redirect| n69
  n69 -->|render_template| n432
  n70 -->|redirect| n69
  n71 -->|render_template| n435
  n72 -->|redirect| n29
  n72 -->|render_template| n433
  n73 -->|render_template| n434
  n74 -->|redirect| n29
  n74 -->|render_template| n433
  n75 -->|redirect| n29
  n76 -->|redirect| n30
  n76 -->|render_template| n438
  n78 -->|render_template| n439
  n79 -->|render_template| n440
  n80 -->|redirect| n92
  n81 -->|render_template| n437
  n82 -->|redirect| n83
  n83 -->|render_template| n443
  n84 -->|redirect| n83
  n84 -->|render_template| n443
  n85 -->|redirect| n83
  n87 -->|render_template| n444
  n88 -->|render_template| n445
  n89 -->|redirect| n92
  n91 -->|redirect| n92
  n92 -->|render_template| n517
  n92 -->|render_template| n525
  n93 -->|render_template| n447
  n94 -->|render_template| n448
  n95 -->|redirect| n94
  n96 -->|redirect| n94
  n97 -->|render_template| n441
  n98 -->|redirect| n97
  n98 -->|render_template| n442
  n99 -->|render_template| n444
  n100 -->|redirect| n99
  n100 -->|render_template| n446
  n101 -->|render_template| n467
  n102 -->|render_template| n412
  n103 -->|render_template| n466
  n104 -->|redirect| n110
  n105 -->|render_template| n472
  n106 -->|redirect| n107
  n107 -->|render_template| n488
  n108 -->|redirect| n107
  n110 -->|render_template| n489
  n111 -->|render_template| n518
  n112 -->|render_template| n549
  n113 -->|redirect| n113
  n113 -->|redirect| n116
  n113 -->|render_template| n454
  n114 -->|redirect| n114
  n114 -->|redirect| n116
  n114 -->|render_template| n454
  n115 -->|redirect| n116
  n116 -->|render_template| n455
  n117 -->|render_template| n461
  n120 -->|render_template| n460
  n127 -->|redirect| n128
  n127 -->|redirect| n129
  n128 -->|render_template| n462
  n129 -->|redirect| n128
  n129 -->|render_template| n463
  n131 -->|redirect| n128
  n131 -->|redirect| n129
  n132 -->|render_template| n464
  n133 -->|redirect| n132
  n133 -->|render_template| n461
  n135 -->|render_template| n465
  n139 -->|render_template| n468
  n140 -->|redirect| n31
  n140 -->|render_template| n469
  n141 -->|render_template| n470
  n142 -->|redirect| n31
  n142 -->|render_template| n471
  n143 -->|redirect| n141
  n145 -->|redirect| n153
  n145 -->|render_template| n473
  n146 -->|redirect| n145
  n146 -->|redirect| n153
  n146 -->|render_template| n474
  n147 -->|redirect| n145
  n147 -->|render_template| n475
  n148 -->|render_template| n476
  n149 -->|redirect| n153
  n150 -->|render_template| n477
  n151 -->|render_template| n478
  n152 -->|redirect| n151
  n153 -->|render_template| n479
  n154 -->|render_template| n530
  n155 -->|redirect| n159
  n155 -->|render_template| n480
  n156 -->|redirect| n159
  n157 -->|redirect| n157
  n157 -->|redirect| n159
  n157 -->|render_template| n483
  n158 -->|redirect| n159
  n158 -->|render_template| n481
  n159 -->|render_template| n482
  n160 -->|redirect| n159
  n161 -->|redirect| n159
  n161 -->|redirect| n161
  n161 -->|render_template| n480
  n162 -->|redirect| n159
  n163 -->|render_template| n484
  n164 -->|render_template| n507
  n165 -->|redirect| n173
  n165 -->|render_template| n508
  n167 -->|redirect| n173
  n167 -->|render_template| n509
  n168 -->|redirect| n173
  n169 -->|redirect| n164
  n169 -->|render_template| n510
  n170 -->|render_template| n511
  n171 -->|redirect| n170
  n171 -->|render_template| n511
  n172 -->|render_template| n512
  n173 -->|render_template| n513
  n174 -->|redirect| n159
  n174 -->|redirect| n161
  n175 -->|redirect| n159
  n176 -->|redirect| n173
  n176 -->|render_template| n551
  n177 -->|redirect| n173
  n177 -->|render_template| n551
  n178 -->|redirect| n173
  n182 -->|render_template| n485
  n183 -->|redirect| n184
  n183 -->|render_template| n486
  n184 -->|render_template| n487
  n185 -->|redirect| n182
  n185 -->|render_template| n486
  n186 -->|redirect| n182
  n186 -->|redirect| n184
  n187 -->|render_template| n491
  n188 -->|redirect| n188
  n188 -->|render_template| n492
  n189 -->|redirect| n187
  n190 -->|redirect| n110
  n191 -->|redirect| n199
  n192 -->|redirect| n199
  n192 -->|render_template| n545
  n193 -->|redirect| n199
  n193 -->|render_template| n544
  n194 -->|redirect| n199
  n195 -->|redirect| n199
  n196 -->|redirect| n199
  n196 -->|render_template| n545
  n197 -->|redirect| n199
  n198 -->|redirect| n199
  n199 -->|render_template| n546
  n200 -->|redirect| n199
  n201 -->|render_template| n494
  n202 -->|render_template| n495
  n203 -->|render_template| n496
  n204 -->|redirect| n203
  n205 -->|redirect| n206
  n205 -->|render_template| n498
  n206 -->|render_template| n499
  n207 -->|redirect| n206
  n207 -->|render_template| n498
  n208 -->|redirect| n206
  n210 -->|render_template| n413
  n211 -->|redirect| n210
  n212 -->|redirect| n210
  n213 -->|render_template| n417
  n214 -->|redirect| n213
  n215 -->|render_template| n418
  n216 -->|render_template| n419
  n217 -->|redirect| n213
  n218 -->|render_template| n449
  n219 -->|redirect| n218
  n220 -->|render_template| n450
  n221 -->|redirect| n223
  n222 -->|redirect| n225
  n223 -->|redirect| n225
  n223 -->|render_template| n451
  n224 -->|redirect| n223
  n225 -->|render_template| n452
  n226 -->|render_template| n456
  n227 -->|redirect| n226
  n228 -->|render_template| n457
  n229 -->|redirect| n228
  n229 -->|redirect| n229
  n229 -->|render_template| n459
  n230 -->|render_template| n458
  n231 -->|redirect| n230
  n232 -->|redirect| n246
  n233 -->|redirect| n235
  n234 -->|redirect| n235
  n235 -->|render_template| n490
  n237 -->|redirect| n223
  n237 -->|redirect| n225
  n238 -->|redirect| n239
  n239 -->|render_template| n515
  n240 -->|redirect| n246
  n240 -->|render_template| n521
  n243 -->|redirect| n246
  n243 -->|render_template| n520
  n245 -->|redirect| n245
  n245 -->|render_template| n522
  n246 -->|render_template| n523
  n247 -->|render_template| n524
  n248 -->|render_template| n525
  n249 -->|redirect| n248
  n250 -->|redirect| n248
  n252 -->|redirect| n248
  n253 -->|redirect| n248
  n254 -->|redirect| n248
  n255 -->|redirect| n246
  n256 -->|render_template| n526
  n257 -->|redirect| n259
  n258 -->|redirect| n256
  n259 -->|render_template| n528
  n260 -->|redirect| n262
  n261 -->|redirect| n262
  n262 -->|render_template| n529
  n263 -->|redirect| n267
  n264 -->|render_template| n531
  n265 -->|render_template| n533
  n266 -->|redirect| n265
  n267 -->|render_template| n534
  n268 -->|render_template| n535
  n269 -->|redirect| n246
  n270 -->|render_template| n414
  n271 -->|redirect| n270
  n272 -->|redirect| n272
  n272 -->|render_template| n420
  n274 -->|render_template| n436
  n275 -->|render_template| n453
  n276 -->|render_template| n493
  n277 -->|redirect| n276
  n278 -->|render_template| n501
  n279 -->|redirect| n278
  n279 -->|render_template| n500
  n280 -->|redirect| n279
  n281 -->|render_template| n502
  n282 -->|redirect| n282
  n282 -->|render_template| n503
  n283 -->|redirect| n283
  n283 -->|render_template| n504
  n284 -->|render_template| n505
  n285 -->|redirect| n285
  n285 -->|render_template| n506
  n286 -->|render_template| n536
  n287 -->|render_template| n516
  n288 -->|redirect| n287
  n290 -->|redirect| n287
  n291 -->|redirect| n287
  n292 -->|render_template| n519
  n293 -->|redirect| n294
  n293 -->|render_template| n537
  n294 -->|render_template| n538
  n295 -->|redirect| n294
  n295 -->|render_template| n537
  n296 -->|redirect| n294
  n297 -->|redirect| n300
  n297 -->|render_template| n539
  n298 -->|redirect| n301
  n299 -->|redirect| n301
  n300 -->|render_template| n540
  n301 -->|redirect| n300
  n301 -->|render_template| n539
  n302 -->|redirect| n300
  n306 -->|render_template| n541
  n307 -->|redirect| n308
  n307 -->|render_template| n542
  n308 -->|render_template| n543
  n309 -->|redirect| n306
  n309 -->|render_template| n542
  n310 -->|redirect| n306
  n310 -->|redirect| n308
  n311 -->|redirect| n312
  n311 -->|render_template| n547
  n312 -->|render_template| n548
  n313 -->|redirect| n312
  n313 -->|render_template| n547
  n314 -->|redirect| n312
  n315 -->|artifact_reference| n3
  n315 -->|sql_reference| n352
  n315 -->|sql_reference| n371
  n315 -->|sql_reference| n380
  n315 -->|sql_reference| n390
  n317 -->|sql_reference| n357
  n317 -->|sql_reference| n370
  n317 -->|sql_reference| n390
  n319 -->|sql_reference| n353
  n321 -->|sql_reference| n352
  n321 -->|sql_reference| n360
  n321 -->|sql_reference| n362
  n321 -->|sql_reference| n365
  n322 -->|sql_reference| n352
  n322 -->|sql_reference| n357
  n322 -->|sql_reference| n359
  n322 -->|sql_reference| n360
  n322 -->|sql_reference| n362
  n322 -->|sql_reference| n370
  n322 -->|sql_reference| n371
  n322 -->|sql_reference| n380
  n322 -->|sql_reference| n386
  n322 -->|sql_reference| n389
  n322 -->|sql_reference| n390
  n323 -->|artifact_reference| n3
  n323 -->|sql_reference| n352
  n323 -->|sql_reference| n359
  n323 -->|sql_reference| n362
  n323 -->|sql_reference| n371
  n323 -->|sql_reference| n380
  n323 -->|sql_reference| n386
  n323 -->|sql_reference| n389
  n323 -->|sql_reference| n396
  n323 -->|sql_reference| n399
  n324 -->|sql_reference| n359
  n325 -->|sql_reference| n349
  n325 -->|sql_reference| n350
  n325 -->|sql_reference| n351
  n325 -->|sql_reference| n352
  n325 -->|sql_reference| n354
  n325 -->|sql_reference| n359
  n325 -->|sql_reference| n362
  n325 -->|sql_reference| n371
  n325 -->|sql_reference| n374
  n325 -->|sql_reference| n380
  n325 -->|sql_reference| n386
  n325 -->|sql_reference| n389
  n325 -->|sql_reference| n395
  n325 -->|sql_reference| n396
  n325 -->|sql_reference| n399
  n326 -->|sql_reference| n357
  n326 -->|sql_reference| n370
  n326 -->|sql_reference| n395
  n327 -->|sql_reference| n346
  n327 -->|sql_reference| n348
  n327 -->|sql_reference| n349
  n327 -->|sql_reference| n352
  n327 -->|sql_reference| n360
  n327 -->|sql_reference| n361
  n327 -->|sql_reference| n362
  n327 -->|sql_reference| n365
  n327 -->|sql_reference| n371
  n327 -->|sql_reference| n380
  n327 -->|sql_reference| n385
  n327 -->|sql_reference| n395
  n327 -->|sql_reference| n399
  n328 -->|artifact_reference| n2
  n328 -->|artifact_reference| n3
  n328 -->|sql_reference| n349
  n328 -->|sql_reference| n352
  n328 -->|sql_reference| n360
  n328 -->|sql_reference| n361
  n328 -->|sql_reference| n362
  n328 -->|sql_reference| n364
  n328 -->|sql_reference| n380
  n329 -->|sql_reference| n347
  n330 -->|sql_reference| n349
  n330 -->|sql_reference| n352
  n330 -->|sql_reference| n360
  n330 -->|sql_reference| n361
  n330 -->|sql_reference| n362
  n330 -->|sql_reference| n364
  n330 -->|sql_reference| n380
  n331 -->|artifact_reference| n1
  n331 -->|artifact_reference| n3
  n331 -->|artifact_reference| n4
  n331 -->|sql_reference| n352
  n331 -->|sql_reference| n380
  n333 -->|artifact_reference| n3
  n333 -->|sql_reference| n373
  n333 -->|sql_reference| n383
  n334 -->|artifact_reference| n3
  n334 -->|sql_reference| n373
  n334 -->|sql_reference| n383
  n335 -->|artifact_reference| n3
  n335 -->|sql_reference| n352
  n335 -->|sql_reference| n385
  n335 -->|sql_reference| n395
  n335 -->|sql_reference| n399
  n336 -->|artifact_reference| n3
  n339 -->|sql_reference| n357
  n339 -->|sql_reference| n370
  n339 -->|sql_reference| n390
  n340 -->|sql_reference| n350
  n340 -->|sql_reference| n351
  n340 -->|sql_reference| n374
  n340 -->|sql_reference| n380
  n340 -->|sql_reference| n396
  n341 -->|sql_reference| n352
  n341 -->|sql_reference| n357
  n341 -->|sql_reference| n359
  n341 -->|sql_reference| n360
  n341 -->|sql_reference| n361
  n341 -->|sql_reference| n362
  n341 -->|sql_reference| n371
  n341 -->|sql_reference| n380
  n341 -->|sql_reference| n385
  n341 -->|sql_reference| n386
  n341 -->|sql_reference| n389
  n341 -->|sql_reference| n390
  n341 -->|sql_reference| n395
  n341 -->|sql_reference| n399
  n342 -->|sql_reference| n357
  n342 -->|sql_reference| n370
  n342 -->|sql_reference| n387
  n342 -->|sql_reference| n390
  n344 -->|artifact_reference| n3
  n345 -->|foreign_key| n358
  n346 -->|foreign_key| n352
  n348 -->|foreign_key| n395
  n349 -->|foreign_key| n380
  n350 -->|foreign_key| n352
  n350 -->|foreign_key| n374
  n351 -->|foreign_key| n352
  n351 -->|foreign_key| n396
  n352 -->|foreign_key| n395
  n355 -->|foreign_key| n380
  n356 -->|foreign_key| n380
  n357 -->|foreign_key| n395
  n358 -->|foreign_key| n380
  n360 -->|foreign_key| n352
  n360 -->|foreign_key| n362
  n361 -->|foreign_key| n362
  n361 -->|foreign_key| n380
  n363 -->|foreign_key| n371
  n364 -->|foreign_key| n380
  n366 -->|foreign_key| n367
  n367 -->|foreign_key| n369
  n368 -->|foreign_key| n352
  n369 -->|foreign_key| n352
  n369 -->|foreign_key| n380
  n370 -->|foreign_key| n395
  n371 -->|foreign_key| n380
  n372 -->|foreign_key| n371
  n373 -->|foreign_key| n389
  n375 -->|foreign_key| n352
  n375 -->|foreign_key| n380
  n376 -->|foreign_key| n380
  n380 -->|foreign_key| n352
  n384 -->|foreign_key| n352
  n385 -->|foreign_key| n352
  n385 -->|foreign_key| n380
  n386 -->|foreign_key| n389
  n387 -->|foreign_key| n357
  n387 -->|foreign_key| n395
  n388 -->|foreign_key| n389
  n389 -->|foreign_key| n380
  n391 -->|foreign_key| n380
  n392 -->|foreign_key| n380
  n394 -->|foreign_key| n352
  n398 -->|foreign_key| n352
  n399 -->|foreign_key| n352
  n399 -->|foreign_key| n380
  n402 -->|url_for| n102
  n403 -->|url_for| n303
  n404 -->|url_for| n74
  n404 -->|url_for| n133
  n404 -->|url_for| n134
  n404 -->|url_for| n207
  n405 -->|url_for| n119
  n405 -->|url_for| n128
  n405 -->|url_for| n134
  n405 -->|url_for| n138
  n405 -->|url_for| n292
  n406 -->|url_for| n117
  n406 -->|url_for| n128
  n406 -->|url_for| n133
  n406 -->|url_for| n136
  n406 -->|url_for| n137
  n411 -->|url_for| n39
  n411 -->|url_for| n40
  n411 -->|url_for| n44
  n411 -->|url_for| n207
  n413 -->|url_for| n211
  n413 -->|url_for| n212
  n413 -->|url_for| n285
  n414 -->|url_for| n271
  n415 -->|url_for| n35
  n415 -->|url_for| n132
  n416 -->|url_for| n33
  n416 -->|url_for| n34
  n416 -->|url_for| n35
  n416 -->|url_for| n36
  n416 -->|url_for| n37
  n416 -->|url_for| n132
  n417 -->|url_for| n214
  n417 -->|url_for| n217
  n418 -->|url_for| n216
  n418 -->|url_for| n285
  n419 -->|url_for| n213
  n420 -->|url_for| n273
  n422 -->|url_for| n55
  n423 -->|url_for| n55
  n424 -->|url_for| n207
  n425 -->|url_for| n73
  n425 -->|url_for| n79
  n425 -->|url_for| n81
  n425 -->|url_for| n84
  n425 -->|url_for| n88
  n425 -->|url_for| n93
  n425 -->|url_for| n98
  n425 -->|url_for| n100
  n425 -->|url_for| n110
  n425 -->|url_for| n111
  n425 -->|url_for| n112
  n425 -->|url_for| n116
  n425 -->|url_for| n132
  n425 -->|url_for| n150
  n425 -->|url_for| n154
  n425 -->|url_for| n158
  n425 -->|url_for| n159
  n425 -->|url_for| n173
  n425 -->|url_for| n184
  n425 -->|url_for| n187
  n425 -->|url_for| n206
  n425 -->|url_for| n216
  n425 -->|url_for| n220
  n425 -->|url_for| n225
  n425 -->|url_for| n228
  n425 -->|url_for| n239
  n425 -->|url_for| n246
  n425 -->|url_for| n259
  n425 -->|url_for| n267
  n425 -->|url_for| n284
  n425 -->|url_for| n287
  n425 -->|url_for| n300
  n425 -->|url_for| n308
  n426 -->|url_for| n41
  n426 -->|url_for| n45
  n426 -->|url_for| n47
  n426 -->|url_for| n53
  n426 -->|url_for| n55
  n427 -->|url_for| n41
  n427 -->|url_for| n42
  n427 -->|url_for| n43
  n427 -->|url_for| n45
  n427 -->|url_for| n46
  n427 -->|url_for| n47
  n427 -->|url_for| n48
  n427 -->|url_for| n49
  n427 -->|url_for| n50
  n427 -->|url_for| n51
  n427 -->|url_for| n54
  n427 -->|url_for| n56
  n427 -->|url_for| n206
  n427 -->|url_for| n209
  n429 -->|url_for| n59
  n429 -->|url_for| n73
  n429 -->|url_for| n74
  n430 -->|url_for| n61
  n430 -->|url_for| n62
  n430 -->|url_for| n63
  n430 -->|url_for| n65
  n431 -->|url_for| n73
  n431 -->|url_for| n159
  n431 -->|url_for| n205
  n431 -->|url_for| n207
  n431 -->|url_for| n229
  n432 -->|url_for| n65
  n432 -->|url_for| n66
  n432 -->|url_for| n67
  n432 -->|url_for| n68
  n432 -->|url_for| n69
  n432 -->|url_for| n70
  n433 -->|url_for| n59
  n433 -->|url_for| n60
  n433 -->|url_for| n64
  n433 -->|url_for| n69
  n433 -->|url_for| n71
  n433 -->|url_for| n73
  n433 -->|url_for| n74
  n433 -->|url_for| n97
  n433 -->|url_for| n141
  n433 -->|url_for| n179
  n433 -->|url_for| n180
  n433 -->|url_for| n182
  n433 -->|url_for| n183
  n433 -->|url_for| n184
  n433 -->|url_for| n207
  n433 -->|url_for| n246
  n433 -->|url_for| n304
  n433 -->|url_for| n305
  n433 -->|url_for| n306
  n433 -->|url_for| n307
  n433 -->|url_for| n308
  n434 -->|url_for| n65
  n434 -->|url_for| n69
  n434 -->|url_for| n72
  n434 -->|url_for| n73
  n434 -->|url_for| n74
  n434 -->|url_for| n75
  n435 -->|url_for| n64
  n435 -->|url_for| n73
  n435 -->|url_for| n74
  n436 -->|url_for| n274
  n436 -->|url_for| n303
  n437 -->|url_for| n87
  n438 -->|url_for| n78
  n439 -->|url_for| n76
  n439 -->|url_for| n77
  n439 -->|url_for| n78
  n439 -->|url_for| n164
  n440 -->|url_for| n74
  n440 -->|url_for| n79
  n440 -->|url_for| n88
  n440 -->|url_for| n92
  n440 -->|url_for| n114
  n440 -->|url_for| n159
  n440 -->|url_for| n182
  n440 -->|url_for| n207
  n440 -->|url_for| n306
  n441 -->|url_for| n74
  n441 -->|url_for| n88
  n441 -->|url_for| n92
  n441 -->|url_for| n98
  n441 -->|url_for| n99
  n441 -->|url_for| n114
  n441 -->|url_for| n133
  n441 -->|url_for| n182
  n441 -->|url_for| n207
  n441 -->|url_for| n306
  n442 -->|url_for| n88
  n442 -->|url_for| n97
  n442 -->|url_for| n98
  n443 -->|url_for| n74
  n443 -->|url_for| n79
  n443 -->|url_for| n82
  n443 -->|url_for| n84
  n443 -->|url_for| n85
  n443 -->|url_for| n88
  n443 -->|url_for| n92
  n443 -->|url_for| n93
  n443 -->|url_for| n94
  n443 -->|url_for| n99
  n443 -->|url_for| n132
  n444 -->|url_for| n74
  n444 -->|url_for| n86
  n444 -->|url_for| n87
  n444 -->|url_for| n88
  n444 -->|url_for| n92
  n444 -->|url_for| n100
  n444 -->|url_for| n114
  n444 -->|url_for| n116
  n444 -->|url_for| n182
  n444 -->|url_for| n207
  n444 -->|url_for| n306
  n445 -->|url_for| n79
  n445 -->|url_for| n81
  n445 -->|url_for| n84
  n445 -->|url_for| n88
  n445 -->|url_for| n93
  n445 -->|url_for| n94
  n445 -->|url_for| n99
  n445 -->|url_for| n100
  n446 -->|url_for| n88
  n446 -->|url_for| n99
  n446 -->|url_for| n100
  n447 -->|url_for| n88
  n447 -->|url_for| n92
  n447 -->|url_for| n93
  n448 -->|url_for| n88
  n448 -->|url_for| n94
  n448 -->|url_for| n95
  n448 -->|url_for| n96
  n449 -->|url_for| n202
  n449 -->|url_for| n219
  n449 -->|url_for| n220
  n450 -->|url_for| n218
  n450 -->|url_for| n236
  n451 -->|url_for| n221
  n451 -->|url_for| n222
  n451 -->|url_for| n224
  n451 -->|url_for| n225
  n452 -->|url_for| n222
  n452 -->|url_for| n223
  n453 -->|url_for| n74
  n453 -->|url_for| n275
  n453 -->|url_for| n286
  n454 -->|url_for| n113
  n454 -->|url_for| n114
  n454 -->|url_for| n116
  n455 -->|url_for| n113
  n455 -->|url_for| n114
  n455 -->|url_for| n115
  n455 -->|url_for| n116
  n455 -->|url_for| n287
  n456 -->|url_for| n227
  n456 -->|url_for| n229
  n457 -->|url_for| n226
  n457 -->|url_for| n229
  n457 -->|url_for| n230
  n458 -->|url_for| n231
  n459 -->|url_for| n226
  n459 -->|url_for| n228
  n459 -->|url_for| n230
  n460 -->|url_for| n120
  n460 -->|url_for| n121
  n460 -->|url_for| n122
  n460 -->|url_for| n132
  n460 -->|url_for| n135
  n461 -->|url_for| n119
  n461 -->|url_for| n132
  n461 -->|url_for| n137
  n461 -->|url_for| n303
  n462 -->|url_for| n127
  n462 -->|url_for| n132
  n463 -->|url_for| n128
  n463 -->|url_for| n130
  n463 -->|url_for| n131
  n463 -->|url_for| n132
  n464 -->|url_for| n117
  n464 -->|url_for| n119
  n464 -->|url_for| n120
  n464 -->|url_for| n125
  n464 -->|url_for| n132
  n464 -->|url_for| n133
  n464 -->|url_for| n135
  n464 -->|url_for| n136
  n464 -->|url_for| n137
  n464 -->|url_for| n138
  n465 -->|url_for| n120
  n465 -->|url_for| n132
  n466 -->|url_for| n132
  n466 -->|url_for| n133
  n466 -->|url_for| n210
  n466 -->|url_for| n256
  n466 -->|url_for| n259
  n466 -->|url_for| n312
  n466 -->|url_for| n313
  n467 -->|url_for| n74
  n467 -->|url_for| n101
  n467 -->|url_for| n102
  n467 -->|url_for| n119
  n468 -->|url_for| n141
  n469 -->|url_for| n141
  n469 -->|url_for| n143
  n469 -->|url_for| n144
  n470 -->|url_for| n74
  n470 -->|url_for| n140
  n470 -->|url_for| n142
  n471 -->|url_for| n141
  n472 -->|url_for| n104
  n473 -->|url_for| n145
  n473 -->|url_for| n146
  n473 -->|url_for| n151
  n473 -->|url_for| n153
  n474 -->|url_for| n145
  n475 -->|url_for| n145
  n475 -->|url_for| n153
  n475 -->|url_for| n300
  n476 -->|url_for| n145
  n476 -->|url_for| n148
  n476 -->|url_for| n151
  n476 -->|url_for| n153
  n477 -->|url_for| n147
  n477 -->|url_for| n148
  n477 -->|url_for| n151
  n477 -->|url_for| n153
  n478 -->|url_for| n79
  n478 -->|url_for| n83
  n478 -->|url_for| n93
  n478 -->|url_for| n94
  n478 -->|url_for| n132
  n478 -->|url_for| n152
  n479 -->|url_for| n73
  n479 -->|url_for| n145
  n479 -->|url_for| n153
  n480 -->|url_for| n156
  n480 -->|url_for| n159
  n480 -->|url_for| n174
  n480 -->|url_for| n175
  n481 -->|url_for| n159
  n482 -->|url_for| n155
  n482 -->|url_for| n156
  n482 -->|url_for| n157
  n482 -->|url_for| n159
  n482 -->|url_for| n160
  n482 -->|url_for| n161
  n482 -->|url_for| n162
  n482 -->|url_for| n164
  n482 -->|url_for| n207
  n483 -->|url_for| n159
  n484 -->|url_for| n73
  n484 -->|url_for| n74
  n484 -->|url_for| n167
  n484 -->|url_for| n177
  n485 -->|url_for| n55
  n485 -->|url_for| n74
  n485 -->|url_for| n179
  n485 -->|url_for| n184
  n485 -->|url_for| n185
  n485 -->|url_for| n186
  n485 -->|url_for| n207
  n486 -->|url_for| n182
  n486 -->|url_for| n184
  n487 -->|url_for| n182
  n487 -->|url_for| n183
  n487 -->|url_for| n184
  n487 -->|url_for| n185
  n487 -->|url_for| n186
  n488 -->|url_for| n106
  n488 -->|url_for| n108
  n488 -->|url_for| n109
  n488 -->|url_for| n287
  n488 -->|url_for| n291
  n489 -->|url_for| n65
  n489 -->|url_for| n73
  n489 -->|url_for| n159
  n489 -->|url_for| n206
  n489 -->|url_for| n259
  n490 -->|url_for| n233
  n490 -->|url_for| n234
  n490 -->|url_for| n235
  n491 -->|url_for| n188
  n491 -->|url_for| n235
  n492 -->|url_for| n267
  n493 -->|url_for| n276
  n493 -->|url_for| n277
  n494 -->|url_for| n206
  n494 -->|url_for| n207
  n495 -->|url_for| n139
  n495 -->|url_for| n140
  n495 -->|url_for| n141
  n495 -->|url_for| n142
  n495 -->|url_for| n206
  n495 -->|url_for| n229
  n496 -->|url_for| n204
  n496 -->|url_for| n206
  n498 -->|url_for| n38
  n498 -->|url_for| n44
  n498 -->|url_for| n201
  n498 -->|url_for| n206
  n498 -->|url_for| n207
  n498 -->|url_for| n268
  n499 -->|url_for| n55
  n499 -->|url_for| n78
  n499 -->|url_for| n159
  n499 -->|url_for| n202
  n499 -->|url_for| n205
  n499 -->|url_for| n206
  n499 -->|url_for| n207
  n499 -->|url_for| n208
  n500 -->|url_for| n278
  n500 -->|url_for| n280
  n501 -->|url_for| n279
  n501 -->|url_for| n280
  n502 -->|url_for| n159
  n502 -->|url_for| n287
  n503 -->|url_for| n199
  n504 -->|url_for| n283
  n504 -->|url_for| n284
  n505 -->|url_for| n105
  n505 -->|url_for| n107
  n505 -->|url_for| n199
  n505 -->|url_for| n270
  n505 -->|url_for| n272
  n505 -->|url_for| n274
  n505 -->|url_for| n275
  n505 -->|url_for| n276
  n505 -->|url_for| n278
  n505 -->|url_for| n281
  n505 -->|url_for| n282
  n505 -->|url_for| n283
  n505 -->|url_for| n285
  n505 -->|url_for| n286
  n507 -->|url_for| n169
  n508 -->|url_for| n164
  n508 -->|url_for| n173
  n508 -->|url_for| n285
  n509 -->|url_for| n173
  n511 -->|url_for| n171
  n512 -->|url_for| n173
  n512 -->|url_for| n285
  n513 -->|url_for| n164
  n513 -->|url_for| n165
  n513 -->|url_for| n166
  n513 -->|url_for| n167
  n513 -->|url_for| n168
  n513 -->|url_for| n172
  n513 -->|url_for| n177
  n515 -->|url_for| n238
  n516 -->|url_for| n113
  n516 -->|url_for| n114
  n516 -->|url_for| n159
  n516 -->|url_for| n164
  n516 -->|url_for| n287
  n516 -->|url_for| n290
  n516 -->|url_for| n291
  n517 -->|url_for| n87
  n517 -->|url_for| n89
  n517 -->|url_for| n90
  n517 -->|url_for| n91
  n518 -->|url_for| n74
  n518 -->|url_for| n111
  n518 -->|url_for| n133
  n518 -->|url_for| n164
  n518 -->|url_for| n207
  n518 -->|url_for| n313
  n519 -->|url_for| n119
  n519 -->|url_for| n138
  n519 -->|url_for| n292
  n521 -->|url_for| n246
  n522 -->|url_for| n246
  n522 -->|url_for| n247
  n523 -->|url_for| n240
  n523 -->|url_for| n243
  n523 -->|url_for| n245
  n523 -->|url_for| n246
  n523 -->|url_for| n247
  n523 -->|url_for| n255
  n525 -->|url_for| n246
  n525 -->|url_for| n249
  n525 -->|url_for| n250
  n525 -->|url_for| n251
  n525 -->|url_for| n252
  n525 -->|url_for| n253
  n525 -->|url_for| n254
  n526 -->|url_for| n258
  n526 -->|url_for| n259
  n528 -->|url_for| n237
  n528 -->|url_for| n256
  n528 -->|url_for| n257
  n528 -->|url_for| n285
  n529 -->|url_for| n207
  n529 -->|url_for| n260
  n529 -->|url_for| n261
  n530 -->|url_for| n74
  n531 -->|url_for| n267
  n533 -->|url_for| n266
  n533 -->|url_for| n267
  n534 -->|url_for| n188
  n534 -->|url_for| n207
  n534 -->|url_for| n263
  n534 -->|url_for| n264
  n534 -->|url_for| n265
  n534 -->|url_for| n268
  n535 -->|url_for| n188
  n535 -->|url_for| n267
  n536 -->|url_for| n275
  n537 -->|url_for| n132
  n537 -->|url_for| n294
  n538 -->|url_for| n132
  n538 -->|url_for| n293
  n538 -->|url_for| n294
  n538 -->|url_for| n295
  n538 -->|url_for| n296
  n539 -->|url_for| n298
  n539 -->|url_for| n299
  n539 -->|url_for| n300
  n540 -->|url_for| n99
  n540 -->|url_for| n132
  n540 -->|url_for| n153
  n540 -->|url_for| n297
  n540 -->|url_for| n301
  n540 -->|url_for| n302
  n541 -->|url_for| n74
  n541 -->|url_for| n207
  n541 -->|url_for| n304
  n541 -->|url_for| n308
  n541 -->|url_for| n309
  n541 -->|url_for| n310
  n542 -->|url_for| n306
  n542 -->|url_for| n308
  n543 -->|url_for| n306
  n543 -->|url_for| n307
  n543 -->|url_for| n308
  n543 -->|url_for| n309
  n543 -->|url_for| n310
  n544 -->|url_for| n199
  n545 -->|url_for| n199
  n546 -->|url_for| n191
  n546 -->|url_for| n192
  n546 -->|url_for| n193
  n546 -->|url_for| n194
  n546 -->|url_for| n195
  n546 -->|url_for| n196
  n546 -->|url_for| n197
  n546 -->|url_for| n198
  n546 -->|url_for| n199
  n546 -->|url_for| n200
  n546 -->|url_for| n282
  n547 -->|url_for| n132
  n547 -->|url_for| n312
  n548 -->|url_for| n132
  n548 -->|url_for| n311
  n548 -->|url_for| n312
  n548 -->|url_for| n313
  n548 -->|url_for| n314
  n550 -->|url_for| n110
  n551 -->|url_for| n173
  n551 -->|url_for| n181
```

## Noeuds

- `artifact:csv` (artifact) - CSV
  - meta: `{"extension": "csv", "generated": true}`
- `artifact:docx` (artifact) - DOCX
  - meta: `{"extension": "docx", "generated": true}`
- `artifact:pdf` (artifact) - PDF
  - meta: `{"extension": "pdf", "generated": true}`
- `artifact:zip` (artifact) - ZIP
  - meta: `{"extension": "zip", "generated": true}`
- `blueprint:api_ia` (blueprint) - api_ia
  - path: `routes/api_ia.py`
  - meta: `{"blueprint": "api_ia"}`
- `blueprint:artisans` (blueprint) - artisans
  - path: `routes/artisans.py`
  - meta: `{"blueprint": "artisans"}`
- `blueprint:baux` (blueprint) - baux
  - path: `routes/baux.py`
  - meta: `{"blueprint": "baux"}`
- `blueprint:biens` (blueprint) - biens
  - path: `routes/biens.py`
  - meta: `{"blueprint": "biens"}`
- `blueprint:communications` (blueprint) - communications
  - path: `routes/communications.py`
  - meta: `{"blueprint": "communications"}`
- `blueprint:comptabilite` (blueprint) - comptabilite
  - path: `routes/comptabilite.py`
  - meta: `{"blueprint": "comptabilite"}`
- `blueprint:dashboard` (blueprint) - dashboard
  - path: `routes/dashboard.py`
  - meta: `{"blueprint": "dashboard"}`
- `blueprint:depenses` (blueprint) - depenses
  - path: `routes/depenses.py`
  - meta: `{"blueprint": "depenses"}`
- `blueprint:documents` (blueprint) - documents
  - path: `routes/documents.py`
  - meta: `{"blueprint": "documents"}`
- `blueprint:edl` (blueprint) - edl
  - path: `routes/edl.py`
  - meta: `{"blueprint": "edl"}`
- `blueprint:fiscal` (blueprint) - fiscal
  - path: `routes/fiscal.py`
  - meta: `{"blueprint": "fiscal"}`
- `blueprint:flux` (blueprint) - flux
  - path: `routes/flux.py`
  - meta: `{"blueprint": "flux"}`
- `blueprint:gestionnaires` (blueprint) - gestionnaires
  - path: `routes/gestionnaires.py`
  - meta: `{"blueprint": "gestionnaires"}`
- `blueprint:juridique` (blueprint) - juridique
  - path: `routes/juridique.py`
  - meta: `{"blueprint": "juridique"}`
- `blueprint:locataires` (blueprint) - locataires
  - path: `routes/locataires.py`
  - meta: `{"blueprint": "locataires"}`
- `blueprint:locatif` (blueprint) - locatif
  - path: `routes/locatif/avis.py`
  - meta: `{"blueprint": "locatif"}`
- `blueprint:parametres` (blueprint) - parametres
  - path: `routes/parametres.py`
  - meta: `{"blueprint": "parametres"}`
- `blueprint:rapprochement` (blueprint) - rapprochement
  - path: `routes/rapprochement.py`
  - meta: `{"blueprint": "rapprochement"}`
- `blueprint:recherche_documents` (blueprint) - recherche_documents
  - path: `routes/recherche.py`
  - meta: `{"blueprint": "recherche_documents"}`
- `blueprint:sinistres` (blueprint) - sinistres
  - path: `routes/sinistres.py`
  - meta: `{"blueprint": "sinistres"}`
- `blueprint:societes` (blueprint) - societes
  - path: `routes/societes.py`
  - meta: `{"blueprint": "societes"}`
- `blueprint:syndics` (blueprint) - syndics
  - path: `routes/syndics.py`
  - meta: `{"blueprint": "syndics"}`
- `blueprint:travaux` (blueprint) - travaux
  - path: `routes/travaux.py`
  - meta: `{"blueprint": "travaux"}`
- `endpoint:.artisans_liste` (endpoint) - .artisans_liste
  - meta: `{"endpoint": ".artisans_liste"}`
- `endpoint:.biens_liste` (endpoint) - .biens_liste
  - meta: `{"endpoint": ".biens_liste"}`
- `endpoint:.communications_liste` (endpoint) - .communications_liste
  - meta: `{"endpoint": ".communications_liste"}`
- `endpoint:.edl_detail` (endpoint) - .edl_detail
  - meta: `{"endpoint": ".edl_detail"}`
- `endpoint:api_ia.ia_statut` (endpoint) - api_ia.ia_statut
  - path: `routes/api_ia.py`
  - meta: `{"blueprint": "api_ia", "endpoint": "ia_statut", "function": "ia_statut", "methods": ["GET"], "route": "/api/ia/statut", "routes": ["/api/ia/statut"]}`
- `endpoint:artisans.artisans_ajouter` (endpoint) - artisans.artisans_ajouter
  - path: `routes/artisans.py`
  - meta: `{"blueprint": "artisans", "endpoint": "artisans.artisans_ajouter", "function": "artisans_ajouter", "methods": ["GET", "POST"], "route": "/artisans/ajouter", "routes": ["/artisans/ajouter"]}`
- `endpoint:artisans.artisans_intervention` (endpoint) - artisans.artisans_intervention
  - path: `routes/artisans.py`
  - meta: `{"blueprint": "artisans", "endpoint": "artisans.artisans_intervention", "function": "artisans_intervention", "methods": ["POST"], "route": "/artisans/<id_artisan>/intervention", "routes": ["/artisans/<id_artisan>/intervention"]}`
- `endpoint:artisans.artisans_liste` (endpoint) - artisans.artisans_liste
  - path: `routes/artisans.py`
  - meta: `{"blueprint": "artisans", "endpoint": "artisans.artisans_liste", "function": "artisans_liste", "methods": ["GET"], "route": "/artisans", "routes": ["/artisans"]}`
- `endpoint:artisans.artisans_modifier` (endpoint) - artisans.artisans_modifier
  - path: `routes/artisans.py`
  - meta: `{"blueprint": "artisans", "endpoint": "artisans.artisans_modifier", "function": "artisans_modifier", "methods": ["GET", "POST"], "route": "/artisans/<id_artisan>/modifier", "routes": ["/artisans/<id_artisan>/modifier"]}`
- `endpoint:artisans.artisans_supprimer` (endpoint) - artisans.artisans_supprimer
  - path: `routes/artisans.py`
  - meta: `{"blueprint": "artisans", "endpoint": "artisans.artisans_supprimer", "function": "artisans_supprimer", "methods": ["POST"], "route": "/artisans/<id_artisan>/supprimer", "routes": ["/artisans/<id_artisan>/supprimer"]}`
- `endpoint:baux.acte_reconduction_tacite_apercu` (endpoint) - baux.acte_reconduction_tacite_apercu
  - path: `routes/baux.py`
  - meta: `{"blueprint": "baux", "endpoint": "baux.acte_reconduction_tacite_apercu", "function": "acte_reconduction_tacite_apercu", "methods": ["GET"], "route": "/locataire/<id_locataire>/acte-reconduction-tacite", "routes": ["/locataire/<id_locataire>/acte-reconduction-tacite"]}`
- `endpoint:baux.acte_reconduction_tacite_enregistrer` (endpoint) - baux.acte_reconduction_tacite_enregistrer
  - path: `routes/baux.py`
  - meta: `{"blueprint": "baux", "endpoint": "baux.acte_reconduction_tacite_enregistrer", "function": "acte_reconduction_tacite_enregistrer", "methods": ["POST"], "route": "/locataire/<id_locataire>/acte-reconduction-tacite/enregistrer", "routes": ["/locataire/<id_locataire>/acte-reconduction-tacite/enregistrer"]}`
- `endpoint:baux.acte_reconduction_tacite_telecharger` (endpoint) - baux.acte_reconduction_tacite_telecharger
  - path: `routes/baux.py`
  - meta: `{"blueprint": "baux", "endpoint": "baux.acte_reconduction_tacite_telecharger", "function": "acte_reconduction_tacite_telecharger", "methods": ["POST"], "route": "/locataire/<id_locataire>/acte-reconduction-tacite/telecharger", "routes": ["/locataire/<id_locataire>/acte-reconduction-tacite/telecharger"]}`
- `endpoint:baux.bail_apercu` (endpoint) - baux.bail_apercu
  - path: `routes/baux.py`
  - meta: `{"blueprint": "baux", "endpoint": "baux.bail_apercu", "function": "bail_apercu", "methods": ["GET"], "route": "/bail/<id_locataire>", "routes": ["/bail/<id_locataire>"]}`
- `endpoint:baux.bail_archiver` (endpoint) - baux.bail_archiver
  - path: `routes/baux.py`
  - meta: `{"blueprint": "baux", "endpoint": "baux.bail_archiver", "function": "bail_archiver", "methods": ["POST"], "route": "/bail/<int:id_bail>/archiver", "routes": ["/bail/<int:id_bail>/archiver"]}`
- `endpoint:baux.bail_modifier` (endpoint) - baux.bail_modifier
  - path: `routes/baux.py`
  - meta: `{"blueprint": "baux", "endpoint": "baux.bail_modifier", "function": "bail_modifier", "methods": ["GET", "POST"], "route": "/bail/<int:id_bail>/modifier", "routes": ["/bail/<int:id_bail>/modifier"]}`
- `endpoint:baux.bail_renouveler` (endpoint) - baux.bail_renouveler
  - path: `routes/baux.py`
  - meta: `{"blueprint": "baux", "endpoint": "baux.bail_renouveler", "function": "bail_renouveler", "methods": ["GET", "POST"], "route": "/locataire/<id_locataire>/bail/renouveler", "routes": ["/locataire/<id_locataire>/bail/renouveler"]}`
- `endpoint:baux.bail_signer` (endpoint) - baux.bail_signer
  - path: `routes/baux.py`
  - meta: `{"blueprint": "baux", "endpoint": "baux.bail_signer", "function": "bail_signer", "methods": ["POST"], "route": "/bail/<int:id_bail>/signer", "routes": ["/bail/<int:id_bail>/signer"]}`
- `endpoint:baux.bail_supprimer` (endpoint) - baux.bail_supprimer
  - path: `routes/baux.py`
  - meta: `{"blueprint": "baux", "endpoint": "baux.bail_supprimer", "function": "bail_supprimer", "methods": ["POST"], "route": "/bail/<int:id_bail>/supprimer", "routes": ["/bail/<int:id_bail>/supprimer"]}`
- `endpoint:baux.bail_telecharger` (endpoint) - baux.bail_telecharger
  - path: `routes/baux.py`
  - meta: `{"blueprint": "baux", "endpoint": "baux.bail_telecharger", "function": "bail_telecharger", "methods": ["GET"], "route": "/bail/<id_locataire>/telecharger", "routes": ["/bail/<id_locataire>/telecharger"]}`
- `endpoint:baux.bail_upload_fichier` (endpoint) - baux.bail_upload_fichier
  - path: `routes/baux.py`
  - meta: `{"blueprint": "baux", "endpoint": "baux.bail_upload_fichier", "function": "bail_upload_fichier", "methods": ["POST"], "route": "/bail/<int:id_bail>/upload-fichier", "routes": ["/bail/<int:id_bail>/upload-fichier"]}`
- `endpoint:baux.bail_voir_fichier` (endpoint) - baux.bail_voir_fichier
  - path: `routes/baux.py`
  - meta: `{"blueprint": "baux", "endpoint": "baux.bail_voir_fichier", "function": "bail_voir_fichier", "methods": ["GET"], "route": "/bail/<int:id_bail>/fichier", "routes": ["/bail/<int:id_bail>/fichier"]}`
- `endpoint:baux.baux_apercu_ephemere` (endpoint) - baux.baux_apercu_ephemere
  - path: `routes/baux.py`
  - meta: `{"blueprint": "baux", "endpoint": "baux.baux_apercu_ephemere", "function": "baux_apercu_ephemere", "methods": ["POST"], "route": "/locataire/<id_locataire>/baux/apercu-ephemere", "routes": ["/locataire/<id_locataire>/baux/apercu-ephemere"]}`
- `endpoint:baux.baux_enregistrer_brouillon` (endpoint) - baux.baux_enregistrer_brouillon
  - path: `routes/baux.py`
  - meta: `{"blueprint": "baux", "endpoint": "baux.baux_enregistrer_brouillon", "function": "baux_enregistrer_brouillon", "methods": ["POST"], "route": "/locataire/<id_locataire>/baux/enregistrer-brouillon", "routes": ["/locataire/<id_locataire>/baux/enregistrer-brouillon"]}`
- `endpoint:baux.baux_generer` (endpoint) - baux.baux_generer
  - path: `routes/baux.py`
  - meta: `{"blueprint": "baux", "endpoint": "baux_generer", "function": "baux_generer", "methods": ["POST"], "route": "/locataire/<id_locataire>/baux/generer", "routes": ["/locataire/<id_locataire>/baux/generer"]}`
- `endpoint:baux.baux_global` (endpoint) - baux.baux_global
  - path: `routes/baux.py`
  - meta: `{"blueprint": "baux", "endpoint": "baux.baux_global", "function": "baux_global", "methods": ["GET"], "route": "/baux", "routes": ["/baux"]}`
- `endpoint:baux.baux_importer` (endpoint) - baux.baux_importer
  - path: `routes/baux.py`
  - meta: `{"blueprint": "baux", "endpoint": "baux.baux_importer", "function": "baux_importer", "methods": ["GET", "POST"], "route": "/locataire/<id_locataire>/baux/importer", "routes": ["/locataire/<id_locataire>/baux/importer"]}`
- `endpoint:baux.baux_liste` (endpoint) - baux.baux_liste
  - path: `routes/baux.py`
  - meta: `{"blueprint": "baux", "endpoint": "baux.baux_liste", "function": "baux_liste", "methods": ["GET"], "route": "/locataire/<id_locataire>/baux", "routes": ["/locataire/<id_locataire>/baux"]}`
- `endpoint:baux.baux_telecharger_ephemere` (endpoint) - baux.baux_telecharger_ephemere
  - path: `routes/baux.py`
  - meta: `{"blueprint": "baux", "endpoint": "baux.baux_telecharger_ephemere", "function": "baux_telecharger_ephemere", "methods": ["POST"], "route": "/locataire/<id_locataire>/baux/telecharger-ephemere", "routes": ["/locataire/<id_locataire>/baux/telecharger-ephemere"]}`
- `endpoint:biens.bien_amortissement` (endpoint) - biens.bien_amortissement
  - path: `routes/biens.py`
  - meta: `{"blueprint": "biens", "endpoint": "biens.bien_amortissement", "function": "bien_amortissement", "methods": ["GET"], "route": "/biens/<id_bien>/amortissement", "routes": ["/biens/<id_bien>/amortissement"]}`
- `endpoint:biens.bien_amortissement_init` (endpoint) - biens.bien_amortissement_init
  - path: `routes/biens.py`
  - meta: `{"blueprint": "biens", "endpoint": "bien_amortissement_init", "function": "bien_amortissement_init", "methods": ["POST"], "route": "/biens/<id_bien>/amortissement/init", "routes": ["/biens/<id_bien>/amortissement/init"]}`
- `endpoint:biens.bien_checklist_documents` (endpoint) - biens.bien_checklist_documents
  - path: `routes/biens.py`
  - meta: `{"blueprint": "biens", "endpoint": "biens.bien_checklist_documents", "function": "bien_checklist_documents", "methods": ["GET"], "route": "/biens/<id_bien>/checklist-documents", "routes": ["/biens/<id_bien>/checklist-documents"]}`
- `endpoint:biens.bien_entretien` (endpoint) - biens.bien_entretien
  - path: `routes/biens.py`
  - meta: `{"blueprint": "biens", "endpoint": "biens.bien_entretien", "function": "bien_entretien", "methods": ["GET"], "route": "/biens/<id_bien>/entretien", "routes": ["/biens/<id_bien>/entretien"]}`
- `endpoint:biens.bien_entretien_ajouter` (endpoint) - biens.bien_entretien_ajouter
  - path: `routes/biens.py`
  - meta: `{"blueprint": "biens", "endpoint": "biens.bien_entretien_ajouter", "function": "bien_entretien_ajouter", "methods": ["POST"], "route": "/biens/<id_bien>/entretien/ajouter", "routes": ["/biens/<id_bien>/entretien/ajouter"]}`
- `endpoint:biens.bien_entretien_fait` (endpoint) - biens.bien_entretien_fait
  - path: `routes/biens.py`
  - meta: `{"blueprint": "biens", "endpoint": "biens.bien_entretien_fait", "function": "bien_entretien_fait", "methods": ["POST"], "route": "/biens/entretien/<int:id_entretien>/fait", "routes": ["/biens/entretien/<int:id_entretien>/fait"]}`
- `endpoint:biens.bien_entretien_supprimer` (endpoint) - biens.bien_entretien_supprimer
  - path: `routes/biens.py`
  - meta: `{"blueprint": "biens", "endpoint": "biens.bien_entretien_supprimer", "function": "bien_entretien_supprimer", "methods": ["POST"], "route": "/biens/entretien/<int:id_entretien>/supprimer", "routes": ["/biens/entretien/<int:id_entretien>/supprimer"]}`
- `endpoint:biens.bien_exporter_dossier` (endpoint) - biens.bien_exporter_dossier
  - path: `routes/biens.py`
  - meta: `{"blueprint": "biens", "endpoint": "biens.bien_exporter_dossier", "function": "bien_exporter_dossier", "methods": ["GET"], "route": "/biens/<id_bien>/exporter_dossier", "routes": ["/biens/<id_bien>/exporter_dossier"]}`
- `endpoint:biens.bien_historique` (endpoint) - biens.bien_historique
  - path: `routes/biens.py`
  - meta: `{"blueprint": "biens", "endpoint": "biens.bien_historique", "function": "bien_historique", "methods": ["GET"], "route": "/biens/<id_bien>/historique", "routes": ["/biens/<id_bien>/historique"]}`
- `endpoint:biens.bien_photo_afficher` (endpoint) - biens.bien_photo_afficher
  - path: `routes/biens.py`
  - meta: `{"blueprint": "biens", "endpoint": "biens.bien_photo_afficher", "function": "bien_photo_afficher", "methods": ["GET"], "route": "/biens/photo/<int:id_photo>", "routes": ["/biens/photo/<int:id_photo>"]}`
- `endpoint:biens.bien_photo_modifier` (endpoint) - biens.bien_photo_modifier
  - path: `routes/biens.py`
  - meta: `{"blueprint": "biens", "endpoint": "biens.bien_photo_modifier", "function": "bien_photo_modifier", "methods": ["POST"], "route": "/biens/photo/<int:id_photo>/modifier", "routes": ["/biens/photo/<int:id_photo>/modifier"]}`
- `endpoint:biens.bien_photo_supprimer` (endpoint) - biens.bien_photo_supprimer
  - path: `routes/biens.py`
  - meta: `{"blueprint": "biens", "endpoint": "biens.bien_photo_supprimer", "function": "bien_photo_supprimer", "methods": ["POST"], "route": "/biens/photo/<int:id_photo>/supprimer", "routes": ["/biens/photo/<int:id_photo>/supprimer"]}`
- `endpoint:biens.bien_photos` (endpoint) - biens.bien_photos
  - path: `routes/biens.py`
  - meta: `{"blueprint": "biens", "endpoint": "biens.bien_photos", "function": "bien_photos", "methods": ["GET"], "route": "/biens/<id_bien>/photos", "routes": ["/biens/<id_bien>/photos"]}`
- `endpoint:biens.bien_photos_upload` (endpoint) - biens.bien_photos_upload
  - path: `routes/biens.py`
  - meta: `{"blueprint": "biens", "endpoint": "biens.bien_photos_upload", "function": "bien_photos_upload", "methods": ["POST"], "route": "/biens/<id_bien>/photos/upload", "routes": ["/biens/<id_bien>/photos/upload"]}`
- `endpoint:biens.bien_timeline` (endpoint) - biens.bien_timeline
  - path: `routes/biens.py`
  - meta: `{"blueprint": "biens", "endpoint": "biens.bien_timeline", "function": "bien_timeline", "methods": ["GET"], "route": "/biens/<id_bien>/timeline", "routes": ["/biens/<id_bien>/timeline"]}`
- `endpoint:biens.biens_ajouter` (endpoint) - biens.biens_ajouter
  - path: `routes/biens.py`
  - meta: `{"blueprint": "biens", "endpoint": "biens.biens_ajouter", "function": "biens_ajouter", "methods": ["GET", "POST"], "route": "/biens/ajouter", "routes": ["/biens/ajouter"]}`
- `endpoint:biens.biens_liste` (endpoint) - biens.biens_liste
  - path: `routes/biens.py`
  - meta: `{"blueprint": "biens", "endpoint": "biens.biens_liste", "function": "biens_liste", "methods": ["GET"], "route": "/biens", "routes": ["/biens"]}`
- `endpoint:biens.biens_modifier` (endpoint) - biens.biens_modifier
  - path: `routes/biens.py`
  - meta: `{"blueprint": "biens", "endpoint": "biens.biens_modifier", "function": "biens_modifier", "methods": ["GET", "POST"], "route": "/biens/<id_bien>/modifier", "routes": ["/biens/<id_bien>/modifier"]}`
- `endpoint:biens.biens_supprimer` (endpoint) - biens.biens_supprimer
  - path: `routes/biens.py`
  - meta: `{"blueprint": "biens", "endpoint": "biens.biens_supprimer", "function": "biens_supprimer", "methods": ["POST"], "route": "/biens/<id_bien>/supprimer", "routes": ["/biens/<id_bien>/supprimer"]}`
- `endpoint:communications.communication_ajouter` (endpoint) - communications.communication_ajouter
  - path: `routes/communications.py`
  - meta: `{"blueprint": "communications", "endpoint": "communications.communication_ajouter", "function": "communication_ajouter", "methods": ["GET", "POST"], "route": "/communications/ajouter", "routes": ["/communications/ajouter"]}`
- `endpoint:communications.communication_supprimer` (endpoint) - communications.communication_supprimer
  - path: `routes/communications.py`
  - meta: `{"blueprint": "communications", "endpoint": "communications.communication_supprimer", "function": "communication_supprimer", "methods": ["POST"], "route": "/communications/<int:id_communication>/supprimer", "routes": ["/communications/<int:id_communication>/supprimer"]}`
- `endpoint:communications.communications_liste` (endpoint) - communications.communications_liste
  - path: `routes/communications.py`
  - meta: `{"blueprint": "communications", "endpoint": "communications.communications_liste", "function": "communications_liste", "methods": ["GET"], "route": "/communications", "routes": ["/communications"]}`
- `endpoint:comptabilite.alertes` (endpoint) - comptabilite.alertes
  - path: `routes/comptabilite.py`
  - meta: `{"blueprint": "comptabilite", "endpoint": "comptabilite.alertes", "function": "alertes", "methods": ["GET"], "route": "/comptabilite/alertes", "routes": ["/comptabilite/alertes"]}`
- `endpoint:comptabilite.alias_rapprochement_regul_pluriel` (endpoint) - comptabilite.alias_rapprochement_regul_pluriel
  - path: `routes/comptabilite.py`
  - meta: `{"blueprint": "comptabilite", "endpoint": "alias_rapprochement_regul_pluriel", "function": "alias_rapprochement_regul_pluriel", "methods": ["GET"], "route": "/regularisations/<id_reg>/rapprochement", "routes": ["/regularisations/<id_reg>/rapprochement"]}`
- `endpoint:comptabilite.categories_comptables_lecture` (endpoint) - comptabilite.categories_comptables_lecture
  - path: `routes/comptabilite.py`
  - meta: `{"blueprint": "comptabilite", "endpoint": "comptabilite.categories_comptables_lecture", "function": "categories_comptables_lecture", "methods": ["GET"], "route": "/parametres/categories-comptables", "routes": ["/parametres/categories-comptables"]}`
- `endpoint:comptabilite.cockpit_appliquer_suggestion_releve_bancaire` (endpoint) - comptabilite.cockpit_appliquer_suggestion_releve_bancaire
  - path: `routes/comptabilite.py`
  - meta: `{"blueprint": "comptabilite", "endpoint": "comptabilite.cockpit_appliquer_suggestion_releve_bancaire", "function": "cockpit_appliquer_suggestion_releve_bancaire", "methods": ["POST"], "route": "/comptabilite/cockpit/<id_societe>/releve/<id_ligne>/suggestion/appliquer", "routes": ["/comptabilite/cockpit/<id_societe>/releve/<id_ligne>/suggestion/appliquer"]}`
- `endpoint:comptabilite.cockpit_pre_comptabilite` (endpoint) - comptabilite.cockpit_pre_comptabilite
  - path: `routes/comptabilite.py`
  - meta: `{"blueprint": "comptabilite", "endpoint": "comptabilite.cockpit_pre_comptabilite", "function": "cockpit_pre_comptabilite", "methods": ["GET"], "route": "/comptabilite/cockpit/<id_societe>", "routes": ["/comptabilite/cockpit/<id_societe>"]}`
- `endpoint:comptabilite.cockpit_pre_comptabilite_hub` (endpoint) - comptabilite.cockpit_pre_comptabilite_hub
  - path: `routes/comptabilite.py`
  - meta: `{"blueprint": "comptabilite", "endpoint": "comptabilite.cockpit_pre_comptabilite_hub", "function": "cockpit_pre_comptabilite_hub", "methods": ["GET"], "route": "/comptabilite/cockpit", "routes": ["/comptabilite/cockpit"]}`
- `endpoint:comptabilite.cockpit_rattacher_releve_bancaire` (endpoint) - comptabilite.cockpit_rattacher_releve_bancaire
  - path: `routes/comptabilite.py`
  - meta: `{"blueprint": "comptabilite", "endpoint": "comptabilite.cockpit_rattacher_releve_bancaire", "function": "cockpit_rattacher_releve_bancaire", "methods": ["POST"], "route": "/comptabilite/cockpit/<id_societe>/releve/<id_ligne>/rattacher", "routes": ["/comptabilite/cockpit/<id_societe>/releve/<id_ligne>/rattacher"]}`
- `endpoint:comptabilite.comptabilite_controle_export_csv` (endpoint) - comptabilite.comptabilite_controle_export_csv
  - path: `routes/comptabilite.py`
  - meta: `{"blueprint": "comptabilite", "endpoint": "comptabilite.comptabilite_controle_export_csv", "function": "comptabilite_controle_export_csv", "methods": ["GET"], "route": "/comptabilite-controle/export.csv", "routes": ["/comptabilite-controle/export.csv"]}`
- `endpoint:comptabilite.comptabilite_controle_vue` (endpoint) - comptabilite.comptabilite_controle_vue
  - path: `routes/comptabilite.py`
  - meta: `{"blueprint": "comptabilite", "endpoint": "comptabilite.comptabilite_controle_vue", "function": "comptabilite_controle_vue", "methods": ["GET"], "route": "/comptabilite-controle", "routes": ["/comptabilite-controle"]}`
- `endpoint:comptabilite.dashboard` (endpoint) - comptabilite.dashboard
  - path: `routes/comptabilite.py`
  - meta: `{"blueprint": "comptabilite", "endpoint": "comptabilite.dashboard", "function": "dashboard", "methods": ["GET"], "route": "/comptabilite", "routes": ["/comptabilite", "/comptabilite/"]}`
- `endpoint:comptabilite.rapprochement_generique_creer` (endpoint) - comptabilite.rapprochement_generique_creer
  - path: `routes/comptabilite.py`
  - meta: `{"blueprint": "comptabilite", "endpoint": "comptabilite.rapprochement_generique_creer", "function": "rapprochement_generique_creer", "methods": ["POST"], "route": "/rapprochement/<type_origine>/<id_origine>/creer", "routes": ["/rapprochement/<type_origine>/<id_origine>/creer"]}`
- `endpoint:comptabilite.rapprochement_generique_proposer` (endpoint) - comptabilite.rapprochement_generique_proposer
  - path: `routes/comptabilite.py`
  - meta: `{"blueprint": "comptabilite", "endpoint": "comptabilite.rapprochement_generique_proposer", "function": "rapprochement_generique_proposer", "methods": ["POST"], "route": "/rapprochement/<type_origine>/<id_origine>/proposer", "routes": ["/rapprochement/<type_origine>/<id_origine>/proposer"]}`
- `endpoint:comptabilite.rapprochement_generique_supprimer` (endpoint) - comptabilite.rapprochement_generique_supprimer
  - path: `routes/comptabilite.py`
  - meta: `{"blueprint": "comptabilite", "endpoint": "comptabilite.rapprochement_generique_supprimer", "function": "rapprochement_generique_supprimer", "methods": ["POST"], "route": "/rapprochement/<type_origine>/<id_origine>/supprimer", "routes": ["/rapprochement/<type_origine>/<id_origine>/supprimer"]}`
- `endpoint:comptabilite.rapprochement_generique_vue` (endpoint) - comptabilite.rapprochement_generique_vue
  - path: `routes/comptabilite.py`
  - meta: `{"blueprint": "comptabilite", "endpoint": "comptabilite.rapprochement_generique_vue", "function": "rapprochement_generique_vue", "methods": ["GET"], "route": "/rapprochement/<type_origine>/<id_origine>", "routes": ["/rapprochement/<type_origine>/<id_origine>"]}`
- `endpoint:comptabilite.rapprochements_liste` (endpoint) - comptabilite.rapprochements_liste
  - path: `routes/comptabilite.py`
  - meta: `{"blueprint": "comptabilite", "endpoint": "comptabilite.rapprochements_liste", "function": "rapprochements_liste", "methods": ["GET"], "route": "/comptabilite/rapprochements", "routes": ["/comptabilite/rapprochements"]}`
- `endpoint:comptabilite.socle_comptes_exercices` (endpoint) - comptabilite.socle_comptes_exercices
  - path: `routes/comptabilite.py`
  - meta: `{"blueprint": "comptabilite", "endpoint": "comptabilite.socle_comptes_exercices", "function": "socle_comptes_exercices", "methods": ["GET"], "route": "/comptabilite/socle", "routes": ["/comptabilite/socle"]}`
- `endpoint:comptabilite.socle_initialiser_2026` (endpoint) - comptabilite.socle_initialiser_2026
  - path: `routes/comptabilite.py`
  - meta: `{"blueprint": "comptabilite", "endpoint": "comptabilite.socle_initialiser_2026", "function": "socle_initialiser_2026", "methods": ["POST"], "route": "/comptabilite/socle/<id_societe>/initialiser-2026", "routes": ["/comptabilite/socle/<id_societe>/initialiser-2026"]}`
- `endpoint:comptabilite.socle_modifier_exercice` (endpoint) - comptabilite.socle_modifier_exercice
  - path: `routes/comptabilite.py`
  - meta: `{"blueprint": "comptabilite", "endpoint": "comptabilite.socle_modifier_exercice", "function": "socle_modifier_exercice", "methods": ["POST"], "route": "/comptabilite/socle/<id_societe>/exercice/<id_exercice>/modifier", "routes": ["/comptabilite/socle/<id_societe>/exercice/<id_exercice>/modifier"]}`
- `endpoint:comptabilite.vue_bien` (endpoint) - comptabilite.vue_bien
  - path: `routes/comptabilite.py`
  - meta: `{"blueprint": "comptabilite", "endpoint": "comptabilite.vue_bien", "function": "vue_bien", "methods": ["GET"], "route": "/comptabilite/bien/<id_bien>", "routes": ["/comptabilite/bien/<id_bien>"]}`
- `endpoint:comptabilite.vue_bien_hub` (endpoint) - comptabilite.vue_bien_hub
  - path: `routes/comptabilite.py`
  - meta: `{"blueprint": "comptabilite", "endpoint": "comptabilite.vue_bien_hub", "function": "vue_bien_hub", "methods": ["GET"], "route": "/comptabilite/bien", "routes": ["/comptabilite/bien", "/comptabilite/bien/"]}`
- `endpoint:comptabilite.vue_entite` (endpoint) - comptabilite.vue_entite
  - path: `routes/comptabilite.py`
  - meta: `{"blueprint": "comptabilite", "endpoint": "comptabilite.vue_entite", "function": "vue_entite", "methods": ["GET"], "route": "/comptabilite/entite/<id_societe>", "routes": ["/comptabilite/entite/<id_societe>"]}`
- `endpoint:comptabilite.vue_entite_hub` (endpoint) - comptabilite.vue_entite_hub
  - path: `routes/comptabilite.py`
  - meta: `{"blueprint": "comptabilite", "endpoint": "comptabilite.vue_entite_hub", "function": "vue_entite_hub", "methods": ["GET"], "route": "/comptabilite/entite", "routes": ["/comptabilite/entite", "/comptabilite/entite/"]}`
- `endpoint:dashboard.alertes_echeancier` (endpoint) - dashboard.alertes_echeancier
  - path: `routes/dashboard.py`
  - meta: `{"blueprint": "dashboard", "endpoint": "dashboard.alertes_echeancier", "function": "alertes_echeancier", "methods": ["GET"], "route": "/alertes/echeancier", "routes": ["/alertes/echeancier"]}`
- `endpoint:dashboard.alertes_page` (endpoint) - dashboard.alertes_page
  - path: `routes/dashboard.py`
  - meta: `{"blueprint": "dashboard", "endpoint": "dashboard.alertes_page", "function": "alertes_page", "methods": ["GET"], "route": "/alertes", "routes": ["/alertes"]}`
- `endpoint:dashboard.echeances` (endpoint) - dashboard.echeances
  - path: `routes/dashboard.py`
  - meta: `{"blueprint": "dashboard", "endpoint": "echeances", "function": "echeances", "methods": ["GET"], "route": "/echeances", "routes": ["/echeances"]}`
- `endpoint:dashboard.export_excel` (endpoint) - dashboard.export_excel
  - path: `routes/dashboard.py`
  - meta: `{"blueprint": "dashboard", "endpoint": "dashboard.export_excel", "function": "export_excel", "methods": ["GET"], "route": "/export/excel", "routes": ["/export/excel"]}`
- `endpoint:dashboard.export_page` (endpoint) - dashboard.export_page
  - path: `routes/dashboard.py`
  - meta: `{"blueprint": "dashboard", "endpoint": "dashboard.export_page", "function": "export_page", "methods": ["GET"], "route": "/export", "routes": ["/export"]}`
- `endpoint:dashboard.import_acemoney` (endpoint) - dashboard.import_acemoney
  - path: `routes/dashboard.py`
  - meta: `{"blueprint": "dashboard", "endpoint": "dashboard.import_acemoney", "function": "import_acemoney", "methods": ["POST"], "route": "/import/acemoney", "routes": ["/import/acemoney"]}`
- `endpoint:dashboard.import_excel` (endpoint) - dashboard.import_excel
  - path: `routes/dashboard.py`
  - meta: `{"blueprint": "dashboard", "endpoint": "dashboard.import_excel", "function": "import_excel", "methods": ["GET", "POST"], "route": "/import", "routes": ["/import"]}`
- `endpoint:dashboard.import_qif` (endpoint) - dashboard.import_qif
  - path: `routes/dashboard.py`
  - meta: `{"blueprint": "dashboard", "endpoint": "dashboard.import_qif", "function": "import_qif", "methods": ["POST"], "route": "/import/qif", "routes": ["/import/qif"]}`
- `endpoint:dashboard.import_template` (endpoint) - dashboard.import_template
  - path: `routes/dashboard.py`
  - meta: `{"blueprint": "dashboard", "endpoint": "dashboard.import_template", "function": "import_template", "methods": ["GET"], "route": "/import/template", "routes": ["/import/template"]}`
- `endpoint:dashboard.index` (endpoint) - dashboard.index
  - path: `routes/dashboard.py`
  - meta: `{"blueprint": "dashboard", "endpoint": "dashboard.index", "function": "index", "methods": ["GET"], "route": "/", "routes": ["/"]}`
- `endpoint:dashboard.recherche` (endpoint) - dashboard.recherche
  - path: `routes/dashboard.py`
  - meta: `{"blueprint": "dashboard", "endpoint": "dashboard.recherche", "function": "recherche", "methods": ["GET"], "route": "/recherche", "routes": ["/recherche"]}`
- `endpoint:dashboard.tresorerie` (endpoint) - dashboard.tresorerie
  - path: `routes/dashboard.py`
  - meta: `{"blueprint": "dashboard", "endpoint": "dashboard.tresorerie", "function": "tresorerie", "methods": ["GET"], "route": "/tresorerie", "routes": ["/tresorerie"]}`
- `endpoint:depenses.depense_ajouter` (endpoint) - depenses.depense_ajouter
  - path: `routes/depenses.py`
  - meta: `{"blueprint": "depenses", "endpoint": "depenses.depense_ajouter", "function": "depense_ajouter", "methods": ["GET", "POST"], "route": "/depenses/ajouter", "routes": ["/depenses/ajouter"]}`
- `endpoint:depenses.depense_modifier` (endpoint) - depenses.depense_modifier
  - path: `routes/depenses.py`
  - meta: `{"blueprint": "depenses", "endpoint": "depenses.depense_modifier", "function": "depense_modifier", "methods": ["GET", "POST"], "route": "/depenses/<id_depense>/modifier", "routes": ["/depenses/<id_depense>/modifier"]}`
- `endpoint:depenses.depense_supprimer` (endpoint) - depenses.depense_supprimer
  - path: `routes/depenses.py`
  - meta: `{"blueprint": "depenses", "endpoint": "depenses.depense_supprimer", "function": "depense_supprimer", "methods": ["POST"], "route": "/depenses/<id_depense>/supprimer", "routes": ["/depenses/<id_depense>/supprimer"]}`
- `endpoint:depenses.depenses_liste` (endpoint) - depenses.depenses_liste
  - path: `routes/depenses.py`
  - meta: `{"blueprint": "depenses", "endpoint": "depenses.depenses_liste", "function": "depenses_liste", "methods": ["GET"], "route": "/depenses", "routes": ["/depenses"]}`
- `endpoint:documents.documents_ajouter` (endpoint) - documents.documents_ajouter
  - path: `routes/documents.py`
  - meta: `{"blueprint": "documents", "endpoint": "documents.documents_ajouter", "function": "documents_ajouter", "methods": ["GET", "POST"], "route": "/documents/ajouter", "routes": ["/documents/ajouter"]}`
- `endpoint:documents.documents_analyser_gemma` (endpoint) - documents.documents_analyser_gemma
  - path: `routes/documents.py`
  - meta: `{"blueprint": "documents", "endpoint": "documents_analyser_gemma", "function": "documents_analyser_gemma", "methods": ["POST"], "route": "/documents/<id_document>/analyser_gemma", "routes": ["/documents/<id_document>/analyser_gemma"]}`
- `endpoint:documents.documents_apercu_niveau3` (endpoint) - documents.documents_apercu_niveau3
  - path: `routes/documents.py`
  - meta: `{"blueprint": "documents", "endpoint": "documents.documents_apercu_niveau3", "function": "documents_apercu_niveau3", "methods": ["GET"], "route": "/documents/<id_document>/apercu", "routes": ["/documents/<id_document>/apercu"]}`
- `endpoint:documents.documents_archivage` (endpoint) - documents.documents_archivage
  - path: `routes/documents.py`
  - meta: `{"blueprint": "documents", "endpoint": "documents.documents_archivage", "function": "documents_archivage", "methods": ["GET"], "route": "/documents/archivage", "routes": ["/documents/archivage"]}`
- `endpoint:documents.documents_archiver_multiple` (endpoint) - documents.documents_archiver_multiple
  - path: `routes/documents.py`
  - meta: `{"blueprint": "documents", "endpoint": "documents.documents_archiver_multiple", "function": "documents_archiver_multiple", "methods": ["POST"], "route": "/documents/archiver_multiple", "routes": ["/documents/archiver_multiple"]}`
- `endpoint:documents.documents_archiver_prudent` (endpoint) - documents.documents_archiver_prudent
  - path: `routes/documents.py`
  - meta: `{"blueprint": "documents", "endpoint": "documents.documents_archiver_prudent", "function": "documents_archiver_prudent", "methods": ["POST"], "route": "/documents/<id_document>/archiver_prudent", "routes": ["/documents/<id_document>/archiver_prudent"]}`
- `endpoint:documents.documents_definir_annee` (endpoint) - documents.documents_definir_annee
  - path: `routes/documents.py`
  - meta: `{"blueprint": "documents", "endpoint": "documents_definir_annee", "function": "documents_definir_annee", "methods": ["POST"], "route": "/documents/<id_document>/definir_annee", "routes": ["/documents/<id_document>/definir_annee"]}`
- `endpoint:documents.documents_delier_locataire` (endpoint) - documents.documents_delier_locataire
  - path: `routes/documents.py`
  - meta: `{"blueprint": "documents", "endpoint": "documents_delier_locataire", "function": "documents_delier_locataire", "methods": ["POST"], "route": "/documents/<id_document>/delier_locataire", "routes": ["/documents/<id_document>/delier_locataire"]}`
- `endpoint:documents.documents_desarchiver` (endpoint) - documents.documents_desarchiver
  - path: `routes/documents.py`
  - meta: `{"blueprint": "documents", "endpoint": "documents.documents_desarchiver", "function": "documents_desarchiver", "methods": ["POST"], "route": "/documents/<id_document>/desarchiver", "routes": ["/documents/<id_document>/desarchiver"]}`
- `endpoint:documents.documents_desarchiver_prudent` (endpoint) - documents.documents_desarchiver_prudent
  - path: `routes/documents.py`
  - meta: `{"blueprint": "documents", "endpoint": "documents_desarchiver_prudent", "function": "documents_desarchiver_prudent", "methods": ["POST"], "route": "/documents/<id_document>/desarchiver_prudent", "routes": ["/documents/<id_document>/desarchiver_prudent"]}`
- `endpoint:documents.documents_importer_analyser` (endpoint) - documents.documents_importer_analyser
  - path: `routes/documents.py`
  - meta: `{"blueprint": "documents", "endpoint": "documents.documents_importer_analyser", "function": "documents_importer_analyser", "methods": ["POST"], "route": "/documents/importer/analyser", "routes": ["/documents/importer/analyser"]}`
- `endpoint:documents.documents_importer_formulaire` (endpoint) - documents.documents_importer_formulaire
  - path: `routes/documents.py`
  - meta: `{"blueprint": "documents", "endpoint": "documents.documents_importer_formulaire", "function": "documents_importer_formulaire", "methods": ["GET"], "route": "/documents/importer", "routes": ["/documents/importer"]}`
- `endpoint:documents.documents_importer_preview` (endpoint) - documents.documents_importer_preview
  - path: `routes/documents.py`
  - meta: `{"blueprint": "documents", "endpoint": "documents.documents_importer_preview", "function": "documents_importer_preview", "methods": ["GET"], "route": "/documents/importer/preview/<id_session>", "routes": ["/documents/importer/preview/<id_session>"]}`
- `endpoint:documents.documents_importer_preview_fichier` (endpoint) - documents.documents_importer_preview_fichier
  - path: `routes/documents.py`
  - meta: `{"blueprint": "documents", "endpoint": "documents.documents_importer_preview_fichier", "function": "documents_importer_preview_fichier", "methods": ["GET"], "route": "/documents/importer/preview/<id_session>/fichier", "routes": ["/documents/importer/preview/<id_session>/fichier"]}`
- `endpoint:documents.documents_importer_sauvegarder` (endpoint) - documents.documents_importer_sauvegarder
  - path: `routes/documents.py`
  - meta: `{"blueprint": "documents", "endpoint": "documents.documents_importer_sauvegarder", "function": "documents_importer_sauvegarder", "methods": ["POST"], "route": "/documents/importer/sauvegarder", "routes": ["/documents/importer/sauvegarder"]}`
- `endpoint:documents.documents_liste` (endpoint) - documents.documents_liste
  - path: `routes/documents.py`
  - meta: `{"blueprint": "documents", "endpoint": "documents.documents_liste", "function": "documents_liste", "methods": ["GET"], "route": "/documents", "routes": ["/documents"]}`
- `endpoint:documents.documents_modifier` (endpoint) - documents.documents_modifier
  - path: `routes/documents.py`
  - meta: `{"blueprint": "documents", "endpoint": "documents.documents_modifier", "function": "documents_modifier", "methods": ["GET", "POST"], "route": "/documents/<id_document>/modifier", "routes": ["/documents/<id_document>/modifier"]}`
- `endpoint:documents.documents_rattacher_locataire` (endpoint) - documents.documents_rattacher_locataire
  - path: `routes/documents.py`
  - meta: `{"blueprint": "documents", "endpoint": "documents.documents_rattacher_locataire", "function": "documents_rattacher_locataire", "methods": ["POST"], "route": "/documents/<id_document>/rattacher_locataire", "routes": ["/documents/<id_document>/rattacher_locataire"]}`
- `endpoint:documents.documents_sans_date` (endpoint) - documents.documents_sans_date
  - path: `routes/documents.py`
  - meta: `{"blueprint": "documents", "endpoint": "documents.documents_sans_date", "function": "documents_sans_date", "methods": ["GET"], "route": "/documents/sans_date", "routes": ["/documents/sans_date"]}`
- `endpoint:documents.documents_supprimer` (endpoint) - documents.documents_supprimer
  - path: `routes/documents.py`
  - meta: `{"blueprint": "documents", "endpoint": "documents.documents_supprimer", "function": "documents_supprimer", "methods": ["POST"], "route": "/documents/<id_document>/supprimer", "routes": ["/documents/<id_document>/supprimer"]}`
- `endpoint:documents.documents_telecharger` (endpoint) - documents.documents_telecharger
  - path: `routes/documents.py`
  - meta: `{"blueprint": "documents", "endpoint": "documents.documents_telecharger", "function": "documents_telecharger", "methods": ["GET"], "route": "/documents/<id_document>/telecharger", "routes": ["/documents/<id_document>/telecharger"]}`
- `endpoint:documents.documents_telecharger_niveau3` (endpoint) - documents.documents_telecharger_niveau3
  - path: `routes/documents.py`
  - meta: `{"blueprint": "documents", "endpoint": "documents.documents_telecharger_niveau3", "function": "documents_telecharger_niveau3", "methods": ["GET"], "route": "/documents/<id_document>/telecharger_niveau3", "routes": ["/documents/<id_document>/telecharger_niveau3"]}`
- `endpoint:edl.edl_comparer` (endpoint) - edl.edl_comparer
  - path: `routes/edl.py`
  - meta: `{"blueprint": "edl", "endpoint": "edl.edl_comparer", "function": "edl_comparer", "methods": ["GET"], "route": "/edl/comparer/<id_locataire>/<id_bien>", "routes": ["/edl/comparer/<id_locataire>/<id_bien>"]}`
- `endpoint:edl.edl_detail` (endpoint) - edl.edl_detail
  - path: `routes/edl.py`
  - meta: `{"blueprint": "edl", "endpoint": "edl.edl_detail", "function": "edl_detail", "methods": ["GET", "POST"], "route": "/edl/<int:id_edl>", "routes": ["/edl/<int:id_edl>"]}`
- `endpoint:edl.edl_liste` (endpoint) - edl.edl_liste
  - path: `routes/edl.py`
  - meta: `{"blueprint": "edl", "endpoint": "edl.edl_liste", "function": "edl_liste", "methods": ["GET"], "route": "/bien/<id_bien>/edl", "routes": ["/bien/<id_bien>/edl"]}`
- `endpoint:edl.edl_nouveau` (endpoint) - edl.edl_nouveau
  - path: `routes/edl.py`
  - meta: `{"blueprint": "edl", "endpoint": "edl.edl_nouveau", "function": "edl_nouveau", "methods": ["GET", "POST"], "route": "/bien/<id_bien>/edl/nouveau", "routes": ["/bien/<id_bien>/edl/nouveau"]}`
- `endpoint:edl.edl_valider` (endpoint) - edl.edl_valider
  - path: `routes/edl.py`
  - meta: `{"blueprint": "edl", "endpoint": "edl.edl_valider", "function": "edl_valider", "methods": ["POST"], "route": "/edl/<int:id_edl>/valider", "routes": ["/edl/<int:id_edl>/valider"]}`
- `endpoint:edl.telecharger_document_edl` (endpoint) - edl.telecharger_document_edl
  - path: `routes/edl.py`
  - meta: `{"blueprint": "edl", "endpoint": "edl.telecharger_document_edl", "function": "telecharger_document_edl", "methods": ["GET"], "route": "/edl/<int:id_edl>/document", "routes": ["/edl/<int:id_edl>/document"]}`
- `endpoint:fiscal.fiscal_2072` (endpoint) - fiscal.fiscal_2072
  - path: `routes/fiscal.py`
  - meta: `{"blueprint": "fiscal", "endpoint": "fiscal.fiscal_2072", "function": "fiscal_2072", "methods": ["GET"], "route": "/fiscal/2072/<id_societe>", "routes": ["/fiscal/2072/<id_societe>"]}`
- `endpoint:fiscal.fiscal_2072_attestation` (endpoint) - fiscal.fiscal_2072_attestation
  - path: `routes/fiscal.py`
  - meta: `{"blueprint": "fiscal", "endpoint": "fiscal.fiscal_2072_attestation", "function": "fiscal_2072_attestation", "methods": ["GET"], "route": "/fiscal/2072/<id_societe>/attestation/<id_associe>", "routes": ["/fiscal/2072/<id_societe>/attestation/<id_associe>"]}`
- `endpoint:fiscal.fiscal_2072_choix` (endpoint) - fiscal.fiscal_2072_choix
  - path: `routes/fiscal.py`
  - meta: `{"blueprint": "fiscal", "endpoint": "fiscal.fiscal_2072_choix", "function": "fiscal_2072_choix", "methods": ["GET"], "route": "/fiscal/2072", "routes": ["/fiscal/2072"]}`
- `endpoint:fiscal.fiscal_consolidee` (endpoint) - fiscal.fiscal_consolidee
  - path: `routes/fiscal.py`
  - meta: `{"blueprint": "fiscal", "endpoint": "fiscal.fiscal_consolidee", "function": "fiscal_consolidee", "methods": ["GET"], "route": "/fiscal/consolidee", "routes": ["/fiscal/consolidee"]}`
- `endpoint:fiscal.fiscal_export` (endpoint) - fiscal.fiscal_export
  - path: `routes/fiscal.py`
  - meta: `{"blueprint": "fiscal", "endpoint": "fiscal_export", "function": "fiscal_export", "methods": ["GET"], "route": "/fiscal/export/<id_societe>", "routes": ["/fiscal/export/<id_societe>"]}`
- `endpoint:fiscal.fiscal_hub` (endpoint) - fiscal.fiscal_hub
  - path: `routes/fiscal.py`
  - meta: `{"blueprint": "fiscal", "endpoint": "fiscal.fiscal_hub", "function": "fiscal_hub", "methods": ["GET"], "route": "/fiscal/hub", "routes": ["/fiscal/hub"]}`
- `endpoint:fiscal.fiscal_preparation` (endpoint) - fiscal.fiscal_preparation
  - path: `routes/fiscal.py`
  - meta: `{"blueprint": "fiscal", "endpoint": "fiscal.fiscal_preparation", "function": "fiscal_preparation", "methods": ["GET"], "route": "/fiscal/preparation", "routes": ["/fiscal/preparation"]}`
- `endpoint:fiscal.fiscal_preparation_export` (endpoint) - fiscal.fiscal_preparation_export
  - path: `routes/fiscal.py`
  - meta: `{"blueprint": "fiscal", "endpoint": "fiscal.fiscal_preparation_export", "function": "fiscal_preparation_export", "methods": ["GET"], "route": "/fiscal/preparation/export/<id_societe>", "routes": ["/fiscal/preparation/export/<id_societe>"]}`
- `endpoint:fiscal.fiscal_synthese` (endpoint) - fiscal.fiscal_synthese
  - path: `routes/fiscal.py`
  - meta: `{"blueprint": "fiscal", "endpoint": "fiscal.fiscal_synthese", "function": "fiscal_synthese", "methods": ["GET"], "route": "/fiscal", "routes": ["/fiscal"]}`
- `endpoint:fiscal.rentabilite_liste` (endpoint) - fiscal.rentabilite_liste
  - path: `routes/fiscal.py`
  - meta: `{"blueprint": "fiscal", "endpoint": "fiscal.rentabilite_liste", "function": "rentabilite_liste", "methods": ["GET"], "route": "/rentabilite", "routes": ["/rentabilite"]}`
- `endpoint:flux.flux_ajouter` (endpoint) - flux.flux_ajouter
  - path: `routes/flux.py`
  - meta: `{"blueprint": "flux", "endpoint": "flux.flux_ajouter", "function": "flux_ajouter", "methods": ["GET", "POST"], "route": "/flux/ajouter", "routes": ["/flux/ajouter"]}`
- `endpoint:flux.flux_derapprocher` (endpoint) - flux.flux_derapprocher
  - path: `routes/flux.py`
  - meta: `{"blueprint": "flux", "endpoint": "flux.flux_derapprocher", "function": "flux_derapprocher", "methods": ["POST"], "route": "/flux/<id_transaction>/derapprocher", "routes": ["/flux/<id_transaction>/derapprocher"]}`
- `endpoint:flux.flux_enregistrer_paiement` (endpoint) - flux.flux_enregistrer_paiement
  - path: `routes/flux.py`
  - meta: `{"blueprint": "flux", "endpoint": "flux.flux_enregistrer_paiement", "function": "flux_enregistrer_paiement", "methods": ["GET", "POST"], "route": "/flux/<id_transaction>/paiement", "routes": ["/flux/<id_transaction>/paiement"]}`
- `endpoint:flux.flux_generer` (endpoint) - flux.flux_generer
  - path: `routes/flux.py`
  - meta: `{"blueprint": "flux", "endpoint": "flux.flux_generer", "function": "flux_generer", "methods": ["GET", "POST"], "route": "/flux/generer", "routes": ["/flux/generer"]}`
- `endpoint:flux.flux_liste` (endpoint) - flux.flux_liste
  - path: `routes/flux.py`
  - meta: `{"blueprint": "flux", "endpoint": "flux.flux_liste", "function": "flux_liste", "methods": ["GET"], "route": "/flux", "routes": ["/flux"]}`
- `endpoint:flux.flux_marquer_paye` (endpoint) - flux.flux_marquer_paye
  - path: `routes/flux.py`
  - meta: `{"blueprint": "flux", "endpoint": "flux.flux_marquer_paye", "function": "flux_marquer_paye", "methods": ["POST"], "route": "/flux/<id_transaction>/marquer_paye", "routes": ["/flux/<id_transaction>/marquer_paye"]}`
- `endpoint:flux.flux_modifier` (endpoint) - flux.flux_modifier
  - path: `routes/flux.py`
  - meta: `{"blueprint": "flux", "endpoint": "flux.flux_modifier", "function": "flux_modifier", "methods": ["GET", "POST"], "route": "/flux/<id_transaction>/modifier", "routes": ["/flux/<id_transaction>/modifier"]}`
- `endpoint:flux.flux_supprimer` (endpoint) - flux.flux_supprimer
  - path: `routes/flux.py`
  - meta: `{"blueprint": "flux", "endpoint": "flux.flux_supprimer", "function": "flux_supprimer", "methods": ["POST"], "route": "/flux/<id_transaction>/supprimer", "routes": ["/flux/<id_transaction>/supprimer"]}`
- `endpoint:flux.gestion_deleguee_synthese` (endpoint) - flux.gestion_deleguee_synthese
  - path: `routes/flux.py`
  - meta: `{"blueprint": "flux", "endpoint": "gestion_deleguee_synthese", "function": "gestion_deleguee_synthese", "methods": ["GET"], "route": "/gestion-deleguee", "routes": ["/gestion-deleguee"]}`
- `endpoint:flux.quittance_apercu` (endpoint) - flux.quittance_apercu
  - path: `routes/flux.py`
  - meta: `{"blueprint": "flux", "endpoint": "flux.quittance_apercu", "function": "quittance_apercu", "methods": ["GET"], "route": "/quittances/<id_transaction>", "routes": ["/quittances/<id_transaction>"]}`
- `endpoint:flux.quittance_envoyer` (endpoint) - flux.quittance_envoyer
  - path: `routes/flux.py`
  - meta: `{"blueprint": "flux", "endpoint": "flux.quittance_envoyer", "function": "quittance_envoyer", "methods": ["GET", "POST"], "route": "/quittances/<id_transaction>/envoyer", "routes": ["/quittances/<id_transaction>/envoyer"]}`
- `endpoint:flux.quittance_importee_fichier` (endpoint) - flux.quittance_importee_fichier
  - path: `routes/flux.py`
  - meta: `{"blueprint": "flux", "endpoint": "flux.quittance_importee_fichier", "function": "quittance_importee_fichier", "methods": ["GET"], "route": "/quittances-importees/<id_quittance>/fichier", "routes": ["/quittances-importees/<id_quittance>/fichier"]}`
- `endpoint:flux.quittance_importee_form` (endpoint) - flux.quittance_importee_form
  - path: `routes/flux.py`
  - meta: `{"blueprint": "flux", "endpoint": "flux.quittance_importee_form", "function": "quittance_importee_form", "methods": ["GET", "POST"], "route": "/quittances/importer", "routes": ["/quittances/importer"]}`
- `endpoint:flux.quittance_importee_supprimer` (endpoint) - flux.quittance_importee_supprimer
  - path: `routes/flux.py`
  - meta: `{"blueprint": "flux", "endpoint": "flux.quittance_importee_supprimer", "function": "quittance_importee_supprimer", "methods": ["POST"], "route": "/quittances-importees/<id_quittance>/supprimer", "routes": ["/quittances-importees/<id_quittance>/supprimer"]}`
- `endpoint:flux.quittance_pdf` (endpoint) - flux.quittance_pdf
  - path: `routes/flux.py`
  - meta: `{"blueprint": "flux", "endpoint": "flux.quittance_pdf", "function": "quittance_pdf", "methods": ["GET"], "route": "/quittances/<id_transaction>/pdf", "routes": ["/quittances/<id_transaction>/pdf"]}`
- `endpoint:flux.quittance_trimestrielle` (endpoint) - flux.quittance_trimestrielle
  - path: `routes/flux.py`
  - meta: `{"blueprint": "flux", "endpoint": "flux.quittance_trimestrielle", "function": "quittance_trimestrielle", "methods": ["GET"], "route": "/quittances/trimestrielle/<id_locataire>", "routes": ["/quittances/trimestrielle/<id_locataire>"]}`
- `endpoint:flux.quittance_trimestrielle_pdf` (endpoint) - flux.quittance_trimestrielle_pdf
  - path: `routes/flux.py`
  - meta: `{"blueprint": "flux", "endpoint": "flux.quittance_trimestrielle_pdf", "function": "quittance_trimestrielle_pdf", "methods": ["GET"], "route": "/quittances/trimestrielle/<id_locataire>/pdf", "routes": ["/quittances/trimestrielle/<id_locataire>/pdf"]}`
- `endpoint:flux.quittances_envoyer_mois` (endpoint) - flux.quittances_envoyer_mois
  - path: `routes/flux.py`
  - meta: `{"blueprint": "flux", "endpoint": "flux.quittances_envoyer_mois", "function": "quittances_envoyer_mois", "methods": ["GET", "POST"], "route": "/quittances/envoyer-mois", "routes": ["/quittances/envoyer-mois"]}`
- `endpoint:flux.quittances_liste` (endpoint) - flux.quittances_liste
  - path: `routes/flux.py`
  - meta: `{"blueprint": "flux", "endpoint": "flux.quittances_liste", "function": "quittances_liste", "methods": ["GET"], "route": "/quittances", "routes": ["/quittances"]}`
- `endpoint:flux.supprimer_document_flux` (endpoint) - flux.supprimer_document_flux
  - path: `routes/flux.py`
  - meta: `{"blueprint": "flux", "endpoint": "flux.supprimer_document_flux", "function": "supprimer_document_flux", "methods": ["POST"], "route": "/flux/document/<int:id_document>/supprimer", "routes": ["/flux/document/<int:id_document>/supprimer"]}`
- `endpoint:flux.telecharger_document_flux` (endpoint) - flux.telecharger_document_flux
  - path: `routes/flux.py`
  - meta: `{"blueprint": "flux", "endpoint": "flux.telecharger_document_flux", "function": "telecharger_document_flux", "methods": ["GET"], "route": "/flux/document/<int:id_document>", "routes": ["/flux/document/<int:id_document>"]}`
- `endpoint:flux.versement_gestionnaire_modifier` (endpoint) - flux.versement_gestionnaire_modifier
  - path: `routes/flux.py`
  - meta: `{"blueprint": "flux", "endpoint": "versement_gestionnaire_modifier", "function": "versement_gestionnaire_modifier", "methods": ["GET", "POST"], "route": "/gestion-deleguee/versement/<id_versement>/modifier", "routes": ["/gestion-deleguee/versement/<id_versement>/modifier"]}`
- `endpoint:flux.versement_gestionnaire_nouveau` (endpoint) - flux.versement_gestionnaire_nouveau
  - path: `routes/flux.py`
  - meta: `{"blueprint": "flux", "endpoint": "flux.versement_gestionnaire_nouveau", "function": "versement_gestionnaire_nouveau", "methods": ["GET", "POST"], "route": "/gestion-deleguee/versement/nouveau", "routes": ["/gestion-deleguee/versement/nouveau"]}`
- `endpoint:flux.versement_gestionnaire_supprimer` (endpoint) - flux.versement_gestionnaire_supprimer
  - path: `routes/flux.py`
  - meta: `{"blueprint": "flux", "endpoint": "versement_gestionnaire_supprimer", "function": "versement_gestionnaire_supprimer", "methods": ["POST"], "route": "/gestion-deleguee/versement/<id_versement>/supprimer", "routes": ["/gestion-deleguee/versement/<id_versement>/supprimer"]}`
- `endpoint:gestionnaires.biens_gestionnaires_delier` (endpoint) - gestionnaires.biens_gestionnaires_delier
  - path: `routes/gestionnaires.py`
  - meta: `{"blueprint": "gestionnaires", "endpoint": "gestionnaires.biens_gestionnaires_delier", "function": "biens_gestionnaires_delier", "methods": ["POST"], "route": "/biens/<id_bien>/gestionnaires/<id_gestionnaire>/delier", "routes": ["/biens/<id_bien>/gestionnaires/<id_gestionnaire>/delier"]}`
- `endpoint:gestionnaires.biens_gestionnaires_lier` (endpoint) - gestionnaires.biens_gestionnaires_lier
  - path: `routes/gestionnaires.py`
  - meta: `{"blueprint": "gestionnaires", "endpoint": "gestionnaires.biens_gestionnaires_lier", "function": "biens_gestionnaires_lier", "methods": ["POST"], "route": "/biens/<id_bien>/gestionnaires/lier", "routes": ["/biens/<id_bien>/gestionnaires/lier"]}`
- `endpoint:gestionnaires.gestionnaire_ajouter` (endpoint) - gestionnaires.gestionnaire_ajouter
  - meta: `{"endpoint": "gestionnaires.gestionnaire_ajouter"}`
- `endpoint:gestionnaires.gestionnaire_detail` (endpoint) - gestionnaires.gestionnaire_detail
  - path: `routes/gestionnaires.py`
  - meta: `{"blueprint": "gestionnaires", "endpoint": "gestionnaires.gestionnaire_detail", "function": "gestionnaire_detail", "methods": ["GET"], "route": "/gestionnaires/<id_gestionnaire>", "routes": ["/gestionnaires/<id_gestionnaire>"]}`
- `endpoint:gestionnaires.gestionnaires_ajouter` (endpoint) - gestionnaires.gestionnaires_ajouter
  - path: `routes/gestionnaires.py`
  - meta: `{"blueprint": "gestionnaires", "endpoint": "gestionnaires.gestionnaires_ajouter", "function": "gestionnaires_ajouter", "methods": ["GET", "POST"], "route": "/gestionnaires/ajouter", "routes": ["/gestionnaires/ajouter"]}`
- `endpoint:gestionnaires.gestionnaires_liste` (endpoint) - gestionnaires.gestionnaires_liste
  - path: `routes/gestionnaires.py`
  - meta: `{"blueprint": "gestionnaires", "endpoint": "gestionnaires.gestionnaires_liste", "function": "gestionnaires_liste", "methods": ["GET"], "route": "/gestionnaires", "routes": ["/gestionnaires"]}`
- `endpoint:gestionnaires.gestionnaires_modifier` (endpoint) - gestionnaires.gestionnaires_modifier
  - path: `routes/gestionnaires.py`
  - meta: `{"blueprint": "gestionnaires", "endpoint": "gestionnaires.gestionnaires_modifier", "function": "gestionnaires_modifier", "methods": ["GET", "POST"], "route": "/gestionnaires/<id_gestionnaire>/modifier", "routes": ["/gestionnaires/<id_gestionnaire>/modifier"]}`
- `endpoint:gestionnaires.gestionnaires_supprimer` (endpoint) - gestionnaires.gestionnaires_supprimer
  - path: `routes/gestionnaires.py`
  - meta: `{"blueprint": "gestionnaires", "endpoint": "gestionnaires.gestionnaires_supprimer", "function": "gestionnaires_supprimer", "methods": ["POST"], "route": "/gestionnaires/<id_gestionnaire>/supprimer", "routes": ["/gestionnaires/<id_gestionnaire>/supprimer"]}`
- `endpoint:juridique.indices_hub` (endpoint) - juridique.indices_hub
  - path: `routes/juridique.py`
  - meta: `{"blueprint": "juridique", "endpoint": "juridique.indices_hub", "function": "indices_hub", "methods": ["GET"], "route": "/indices/hub", "routes": ["/indices/hub"]}`
- `endpoint:juridique.indices_irl` (endpoint) - juridique.indices_irl
  - path: `routes/juridique.py`
  - meta: `{"blueprint": "juridique", "endpoint": "juridique.indices_irl", "function": "indices_irl", "methods": ["GET", "POST"], "route": "/indices-irl", "routes": ["/indices-irl"]}`
- `endpoint:juridique.indices_liste` (endpoint) - juridique.indices_liste
  - path: `routes/juridique.py`
  - meta: `{"blueprint": "juridique", "endpoint": "indices_liste", "function": "indices_liste", "methods": ["GET"], "route": "/indices", "routes": ["/indices"]}`
- `endpoint:juridique.rss_alerte_marquer_traite` (endpoint) - juridique.rss_alerte_marquer_traite
  - path: `routes/juridique.py`
  - meta: `{"blueprint": "juridique", "endpoint": "rss_alerte_marquer_traite", "function": "rss_alerte_marquer_traite", "methods": ["POST"], "route": "/rss_alertes/<int:id_alerte>/marquer_traite", "routes": ["/rss_alertes/<int:id_alerte>/marquer_traite"]}`
- `endpoint:juridique.texte_juridique_abroger` (endpoint) - juridique.texte_juridique_abroger
  - path: `routes/juridique.py`
  - meta: `{"blueprint": "juridique", "endpoint": "juridique.texte_juridique_abroger", "function": "texte_juridique_abroger", "methods": ["POST"], "route": "/textes_juridiques/<id_texte>/abroger", "routes": ["/textes_juridiques/<id_texte>/abroger"]}`
- `endpoint:juridique.texte_juridique_ajouter` (endpoint) - juridique.texte_juridique_ajouter
  - path: `routes/juridique.py`
  - meta: `{"blueprint": "juridique", "endpoint": "juridique.texte_juridique_ajouter", "function": "texte_juridique_ajouter", "methods": ["GET", "POST"], "route": "/textes_juridiques/ajouter", "routes": ["/textes_juridiques/ajouter"]}`
- `endpoint:juridique.texte_juridique_consulter_api` (endpoint) - juridique.texte_juridique_consulter_api
  - path: `routes/juridique.py`
  - meta: `{"blueprint": "juridique", "endpoint": "juridique.texte_juridique_consulter_api", "function": "texte_juridique_consulter_api", "methods": ["GET"], "route": "/textes_juridiques/<id_texte>/consulter-api", "routes": ["/textes_juridiques/<id_texte>/consulter-api"]}`
- `endpoint:juridique.texte_juridique_marquer_traite` (endpoint) - juridique.texte_juridique_marquer_traite
  - path: `routes/juridique.py`
  - meta: `{"blueprint": "juridique", "endpoint": "juridique.texte_juridique_marquer_traite", "function": "texte_juridique_marquer_traite", "methods": ["POST"], "route": "/textes_juridiques/<id_texte>/marquer_traite", "routes": ["/textes_juridiques/<id_texte>/marquer_traite"]}`
- `endpoint:juridique.texte_juridique_marquer_verifie_mensuel` (endpoint) - juridique.texte_juridique_marquer_verifie_mensuel
  - path: `routes/juridique.py`
  - meta: `{"blueprint": "juridique", "endpoint": "juridique.texte_juridique_marquer_verifie_mensuel", "function": "texte_juridique_marquer_verifie_mensuel", "methods": ["POST"], "route": "/textes_juridiques/<id_texte>/marquer_verifie_mensuel", "routes": ["/textes_juridiques/<id_texte>/marquer_verifie_mensuel"]}`
- `endpoint:juridique.texte_juridique_modifier` (endpoint) - juridique.texte_juridique_modifier
  - path: `routes/juridique.py`
  - meta: `{"blueprint": "juridique", "endpoint": "juridique.texte_juridique_modifier", "function": "texte_juridique_modifier", "methods": ["GET", "POST"], "route": "/textes_juridiques/<id_texte>/modifier", "routes": ["/textes_juridiques/<id_texte>/modifier"]}`
- `endpoint:juridique.texte_juridique_supprimer` (endpoint) - juridique.texte_juridique_supprimer
  - path: `routes/juridique.py`
  - meta: `{"blueprint": "juridique", "endpoint": "juridique.texte_juridique_supprimer", "function": "texte_juridique_supprimer", "methods": ["POST"], "route": "/textes_juridiques/<id_texte>/supprimer", "routes": ["/textes_juridiques/<id_texte>/supprimer"]}`
- `endpoint:juridique.textes_juridiques_initialiser` (endpoint) - juridique.textes_juridiques_initialiser
  - path: `routes/juridique.py`
  - meta: `{"blueprint": "juridique", "endpoint": "juridique.textes_juridiques_initialiser", "function": "textes_juridiques_initialiser", "methods": ["POST"], "route": "/textes_juridiques/initialiser-articles", "routes": ["/textes_juridiques/initialiser-articles"]}`
- `endpoint:juridique.textes_juridiques_liste` (endpoint) - juridique.textes_juridiques_liste
  - path: `routes/juridique.py`
  - meta: `{"blueprint": "juridique", "endpoint": "juridique.textes_juridiques_liste", "function": "textes_juridiques_liste", "methods": ["GET"], "route": "/textes_juridiques", "routes": ["/textes_juridiques"]}`
- `endpoint:juridique.textes_juridiques_verifier` (endpoint) - juridique.textes_juridiques_verifier
  - path: `routes/juridique.py`
  - meta: `{"blueprint": "juridique", "endpoint": "juridique.textes_juridiques_verifier", "function": "textes_juridiques_verifier", "methods": ["POST"], "route": "/textes_juridiques/verifier", "routes": ["/textes_juridiques/verifier"]}`
- `endpoint:locataires.locataire_dossier_legal` (endpoint) - locataires.locataire_dossier_legal
  - path: `routes/locataires.py`
  - meta: `{"blueprint": "locataires", "endpoint": "locataires.locataire_dossier_legal", "function": "locataire_dossier_legal", "methods": ["GET"], "route": "/locataires/<id_locataire>/dossier-legal", "routes": ["/locataires/<id_locataire>/dossier-legal"]}`
- `endpoint:locataires.locataire_sortie` (endpoint) - locataires.locataire_sortie
  - path: `routes/locataires.py`
  - meta: `{"blueprint": "locataires", "endpoint": "locataires.locataire_sortie", "function": "locataire_sortie", "methods": ["GET", "POST"], "route": "/locataires/<id_locataire>/sortie", "routes": ["/locataires/<id_locataire>/sortie"]}`
- `endpoint:locataires.locataire_sortie_bilan` (endpoint) - locataires.locataire_sortie_bilan
  - path: `routes/locataires.py`
  - meta: `{"blueprint": "locataires", "endpoint": "locataires.locataire_sortie_bilan", "function": "locataire_sortie_bilan", "methods": ["GET"], "route": "/locataires/<id_locataire>/sortie/bilan", "routes": ["/locataires/<id_locataire>/sortie/bilan"]}`
- `endpoint:locataires.locataire_sortie_bilan_pdf` (endpoint) - locataires.locataire_sortie_bilan_pdf
  - path: `routes/locataires.py`
  - meta: `{"blueprint": "locataires", "endpoint": "locataires.locataire_sortie_bilan_pdf", "function": "locataire_sortie_bilan_pdf", "methods": ["GET"], "route": "/locataires/<id_locataire>/sortie/bilan/pdf", "routes": ["/locataires/<id_locataire>/sortie/bilan/pdf"]}`
- `endpoint:locataires.locataires_ajouter` (endpoint) - locataires.locataires_ajouter
  - path: `routes/locataires.py`
  - meta: `{"blueprint": "locataires", "endpoint": "locataires.locataires_ajouter", "function": "locataires_ajouter", "methods": ["GET", "POST"], "route": "/locataires/ajouter", "routes": ["/locataires/ajouter"]}`
- `endpoint:locataires.locataires_liste` (endpoint) - locataires.locataires_liste
  - path: `routes/locataires.py`
  - meta: `{"blueprint": "locataires", "endpoint": "locataires.locataires_liste", "function": "locataires_liste", "methods": ["GET"], "route": "/locataires", "routes": ["/locataires"]}`
- `endpoint:locataires.locataires_modifier` (endpoint) - locataires.locataires_modifier
  - path: `routes/locataires.py`
  - meta: `{"blueprint": "locataires", "endpoint": "locataires.locataires_modifier", "function": "locataires_modifier", "methods": ["GET", "POST"], "route": "/locataires/<id_locataire>/modifier", "routes": ["/locataires/<id_locataire>/modifier"]}`
- `endpoint:locataires.locataires_supprimer` (endpoint) - locataires.locataires_supprimer
  - path: `routes/locataires.py`
  - meta: `{"blueprint": "locataires", "endpoint": "locataires.locataires_supprimer", "function": "locataires_supprimer", "methods": ["POST"], "route": "/locataires/<id_locataire>/supprimer", "routes": ["/locataires/<id_locataire>/supprimer"]}`
- `endpoint:locataires.telecharger_document_locataire` (endpoint) - locataires.telecharger_document_locataire
  - path: `routes/locataires.py`
  - meta: `{"blueprint": "locataires", "endpoint": "locataires.telecharger_document_locataire", "function": "telecharger_document_locataire", "methods": ["GET"], "route": "/locataires/document/<int:id_document>/telecharger", "routes": ["/locataires/document/<int:id_document>/telecharger"]}`
- `endpoint:locatif.alertes_bail` (endpoint) - locatif.alertes_bail
  - path: `routes/locatif/contentieux.py`
  - meta: `{"blueprint": "locatif", "endpoint": "locatif.alertes_bail", "function": "alertes_bail", "methods": ["GET"], "route": "/alertes/bail", "routes": ["/alertes/bail"]}`
- `endpoint:locatif.alertes_bail_desactiver` (endpoint) - locatif.alertes_bail_desactiver
  - path: `routes/locatif/contentieux.py`
  - meta: `{"blueprint": "locatif", "endpoint": "locatif.alertes_bail_desactiver", "function": "alertes_bail_desactiver", "methods": ["POST"], "route": "/alertes/bail/<id_locataire>/desactiver", "routes": ["/alertes/bail/<id_locataire>/desactiver"]}`
- `endpoint:locatif.alertes_bail_email` (endpoint) - locatif.alertes_bail_email
  - path: `routes/locatif/contentieux.py`
  - meta: `{"blueprint": "locatif", "endpoint": "locatif.alertes_bail_email", "function": "alertes_bail_email", "methods": ["POST"], "route": "/alertes/bail/<id_locataire>/email", "routes": ["/alertes/bail/<id_locataire>/email"]}`
- `endpoint:locatif.avis_apercu` (endpoint) - locatif.avis_apercu
  - path: `routes/locatif/avis.py`
  - meta: `{"blueprint": "locatif", "endpoint": "locatif.avis_apercu", "function": "avis_apercu", "methods": ["GET"], "route": "/avis/<id_locataire>", "routes": ["/avis/<id_locataire>"]}`
- `endpoint:locatif.avis_envoyer_email` (endpoint) - locatif.avis_envoyer_email
  - path: `routes/locatif/avis.py`
  - meta: `{"blueprint": "locatif", "endpoint": "locatif.avis_envoyer_email", "function": "avis_envoyer_email", "methods": ["POST"], "route": "/avis/<id_locataire>/email", "routes": ["/avis/<id_locataire>/email"]}`
- `endpoint:locatif.avis_envoyer_mois` (endpoint) - locatif.avis_envoyer_mois
  - path: `routes/locatif/avis.py`
  - meta: `{"blueprint": "locatif", "endpoint": "avis_envoyer_mois", "function": "avis_envoyer_mois", "methods": ["GET", "POST"], "route": "/avis/envoyer-mois", "routes": ["/avis/envoyer-mois"]}`
- `endpoint:locatif.avis_liste` (endpoint) - locatif.avis_liste
  - path: `routes/locatif/avis.py`
  - meta: `{"blueprint": "locatif", "endpoint": "locatif.avis_liste", "function": "avis_liste", "methods": ["GET"], "route": "/avis", "routes": ["/avis"]}`
- `endpoint:locatif.avis_pdf` (endpoint) - locatif.avis_pdf
  - path: `routes/locatif/avis.py`
  - meta: `{"blueprint": "locatif", "endpoint": "locatif.avis_pdf", "function": "avis_pdf", "methods": ["GET"], "route": "/avis/<id_locataire>/pdf", "routes": ["/avis/<id_locataire>/pdf"]}`
- `endpoint:locatif.conge_detail` (endpoint) - locatif.conge_detail
  - path: `routes/locatif/contentieux.py`
  - meta: `{"blueprint": "locatif", "endpoint": "locatif.conge_detail", "function": "conge_detail", "methods": ["GET"], "route": "/conges/<id_locataire>", "routes": ["/conges/<id_locataire>"]}`
- `endpoint:locatif.conge_toggle_checklist` (endpoint) - locatif.conge_toggle_checklist
  - path: `routes/locatif/contentieux.py`
  - meta: `{"blueprint": "locatif", "endpoint": "locatif.conge_toggle_checklist", "function": "conge_toggle_checklist", "methods": ["POST"], "route": "/conges/<id_locataire>/checklist", "routes": ["/conges/<id_locataire>/checklist"]}`
- `endpoint:locatif.conges_liste` (endpoint) - locatif.conges_liste
  - path: `routes/locatif/contentieux.py`
  - meta: `{"blueprint": "locatif", "endpoint": "locatif.conges_liste", "function": "conges_liste", "methods": ["GET"], "route": "/conges", "routes": ["/conges"]}`
- `endpoint:locatif.contentieux_ajouter_action` (endpoint) - locatif.contentieux_ajouter_action
  - path: `routes/locatif/contentieux.py`
  - meta: `{"blueprint": "locatif", "endpoint": "locatif.contentieux_ajouter_action", "function": "contentieux_ajouter_action", "methods": ["POST"], "route": "/contentieux/<id_locataire>/action", "routes": ["/contentieux/<id_locataire>/action"]}`
- `endpoint:locatif.contentieux_clore` (endpoint) - locatif.contentieux_clore
  - path: `routes/locatif/contentieux.py`
  - meta: `{"blueprint": "locatif", "endpoint": "locatif.contentieux_clore", "function": "contentieux_clore", "methods": ["POST"], "route": "/contentieux/<id_locataire>/clore", "routes": ["/contentieux/<id_locataire>/clore"]}`
- `endpoint:locatif.contentieux_detail` (endpoint) - locatif.contentieux_detail
  - path: `routes/locatif/contentieux.py`
  - meta: `{"blueprint": "locatif", "endpoint": "locatif.contentieux_detail", "function": "contentieux_detail", "methods": ["GET"], "route": "/contentieux/<id_locataire>", "routes": ["/contentieux/<id_locataire>"]}`
- `endpoint:locatif.contentieux_escalader` (endpoint) - locatif.contentieux_escalader
  - path: `routes/locatif/contentieux.py`
  - meta: `{"blueprint": "locatif", "endpoint": "locatif.contentieux_escalader", "function": "contentieux_escalader", "methods": ["POST"], "route": "/contentieux/<id_locataire>/escalader", "routes": ["/contentieux/<id_locataire>/escalader"]}`
- `endpoint:locatif.contentieux_liste` (endpoint) - locatif.contentieux_liste
  - path: `routes/locatif/contentieux.py`
  - meta: `{"blueprint": "locatif", "endpoint": "locatif.contentieux_liste", "function": "contentieux_liste", "methods": ["GET"], "route": "/contentieux", "routes": ["/contentieux"]}`
- `endpoint:locatif.dg_lettre_restitution` (endpoint) - locatif.dg_lettre_restitution
  - path: `routes/locatif/dg.py`
  - meta: `{"blueprint": "locatif", "endpoint": "locatif.dg_lettre_restitution", "function": "dg_lettre_restitution", "methods": ["GET"], "route": "/dg/<id_locataire>/lettre", "routes": ["/dg/<id_locataire>/lettre"]}`
- `endpoint:locatif.dg_lettre_restitution_pdf` (endpoint) - locatif.dg_lettre_restitution_pdf
  - path: `routes/locatif/dg.py`
  - meta: `{"blueprint": "locatif", "endpoint": "locatif.dg_lettre_restitution_pdf", "function": "dg_lettre_restitution_pdf", "methods": ["GET"], "route": "/dg/<id_locataire>/lettre/pdf", "routes": ["/dg/<id_locataire>/lettre/pdf"]}`
- `endpoint:locatif.dg_liste` (endpoint) - locatif.dg_liste
  - path: `routes/locatif/dg.py`
  - meta: `{"blueprint": "locatif", "endpoint": "locatif.dg_liste", "function": "dg_liste", "methods": ["GET"], "route": "/dg", "routes": ["/dg"]}`
- `endpoint:locatif.dg_restitution` (endpoint) - locatif.dg_restitution
  - path: `routes/locatif/dg.py`
  - meta: `{"blueprint": "locatif", "endpoint": "locatif.dg_restitution", "function": "dg_restitution", "methods": ["GET", "POST"], "route": "/dg/<id_locataire>", "routes": ["/dg/<id_locataire>"]}`
- `endpoint:locatif.dg_restitution_apercu` (endpoint) - locatif.dg_restitution_apercu
  - path: `routes/locatif/dg.py`
  - meta: `{"blueprint": "locatif", "endpoint": "locatif.dg_restitution_apercu", "function": "dg_restitution_apercu", "methods": ["GET"], "route": "/dg/<id_locataire>/apercu", "routes": ["/dg/<id_locataire>/apercu"]}`
- `endpoint:locatif.dg_restitution_pdf` (endpoint) - locatif.dg_restitution_pdf
  - path: `routes/locatif/dg.py`
  - meta: `{"blueprint": "locatif", "endpoint": "locatif.dg_restitution_pdf", "function": "dg_restitution_pdf", "methods": ["GET"], "route": "/dg/<id_locataire>/pdf", "routes": ["/dg/<id_locataire>/pdf"]}`
- `endpoint:locatif.gestionnaire_regularisations` (endpoint) - locatif.gestionnaire_regularisations
  - path: `routes/locatif/regularisations.py`
  - meta: `{"blueprint": "locatif", "endpoint": "gestionnaire_regularisations", "function": "gestionnaire_regularisations", "methods": ["GET"], "route": "/gestionnaires/<id_gestionnaire>/regularisations", "routes": ["/gestionnaires/<id_gestionnaire>/regularisations"]}`
- `endpoint:locatif.indice_commercial_ajouter` (endpoint) - locatif.indice_commercial_ajouter
  - path: `routes/locatif/indices.py`
  - meta: `{"blueprint": "locatif", "endpoint": "locatif.indice_commercial_ajouter", "function": "indice_commercial_ajouter", "methods": ["POST"], "route": "/indices-commerciaux/ajouter", "routes": ["/indices-commerciaux/ajouter"]}`
- `endpoint:locatif.indice_commercial_supprimer` (endpoint) - locatif.indice_commercial_supprimer
  - path: `routes/locatif/indices.py`
  - meta: `{"blueprint": "locatif", "endpoint": "locatif.indice_commercial_supprimer", "function": "indice_commercial_supprimer", "methods": ["POST"], "route": "/indices-commerciaux/<int:id_indice>/supprimer", "routes": ["/indices-commerciaux/<int:id_indice>/supprimer"]}`
- `endpoint:locatif.indices_commerciaux_liste` (endpoint) - locatif.indices_commerciaux_liste
  - path: `routes/locatif/indices.py`
  - meta: `{"blueprint": "locatif", "endpoint": "locatif.indices_commerciaux_liste", "function": "indices_commerciaux_liste", "methods": ["GET"], "route": "/indices-commerciaux", "routes": ["/indices-commerciaux"]}`
- `endpoint:locatif.locataire_detail` (endpoint) - locatif.locataire_detail
  - meta: `{"endpoint": "locatif.locataire_detail"}`
- `endpoint:locatif.ouvrir_contentieux_route` (endpoint) - locatif.ouvrir_contentieux_route
  - path: `routes/locatif/contentieux.py`
  - meta: `{"blueprint": "locatif", "endpoint": "locatif.ouvrir_contentieux_route", "function": "ouvrir_contentieux_route", "methods": ["POST"], "route": "/contentieux/<id_locataire>/ouvrir", "routes": ["/contentieux/<id_locataire>/ouvrir"]}`
- `endpoint:locatif.rapport_mensuel_pdf` (endpoint) - locatif.rapport_mensuel_pdf
  - path: `routes/locatif/rapports.py`
  - meta: `{"blueprint": "locatif", "endpoint": "locatif.rapport_mensuel_pdf", "function": "rapport_mensuel_pdf", "methods": ["GET"], "route": "/rapports/mensuel", "routes": ["/rapports/mensuel"]}`
- `endpoint:locatif.rapports_liste` (endpoint) - locatif.rapports_liste
  - path: `routes/locatif/rapports.py`
  - meta: `{"blueprint": "locatif", "endpoint": "locatif.rapports_liste", "function": "rapports_liste", "methods": ["GET"], "route": "/rapports", "routes": ["/rapports"]}`
- `endpoint:locatif.regularisation_ajouter` (endpoint) - locatif.regularisation_ajouter
  - path: `routes/locatif/regularisations.py`
  - meta: `{"blueprint": "locatif", "endpoint": "locatif.regularisation_ajouter", "function": "regularisation_ajouter", "methods": ["GET", "POST"], "route": "/regularisation/ajouter", "routes": ["/regularisation/ajouter"]}`
- `endpoint:locatif.regularisation_auto_fill_tiers` (endpoint) - locatif.regularisation_auto_fill_tiers
  - path: `routes/locatif/regularisations.py`
  - meta: `{"blueprint": "locatif", "endpoint": "regularisation_auto_fill_tiers", "function": "regularisation_auto_fill_tiers", "methods": ["GET"], "route": "/regularisation/auto_fill_tiers", "routes": ["/regularisation/auto_fill_tiers"]}`
- `endpoint:locatif.regularisation_charges_auto` (endpoint) - locatif.regularisation_charges_auto
  - path: `routes/locatif/regularisations.py`
  - meta: `{"blueprint": "locatif", "endpoint": "regularisation_charges_auto", "function": "regularisation_charges_auto", "methods": ["GET"], "route": "/regularisation/charges_auto", "routes": ["/regularisation/charges_auto"]}`
- `endpoint:locatif.regularisation_decompte_pdf` (endpoint) - locatif.regularisation_decompte_pdf
  - path: `routes/locatif/regularisations.py`
  - meta: `{"blueprint": "locatif", "endpoint": "locatif.regularisation_decompte_pdf", "function": "regularisation_decompte_pdf", "methods": ["GET"], "route": "/regularisation/<id_reg>/decompte/pdf", "routes": ["/regularisation/<id_reg>/decompte/pdf"]}`
- `endpoint:locatif.regularisation_gemma_analyser` (endpoint) - locatif.regularisation_gemma_analyser
  - path: `routes/locatif/regularisations.py`
  - meta: `{"blueprint": "locatif", "endpoint": "regularisation_gemma_analyser", "function": "regularisation_gemma_analyser", "methods": ["POST"], "route": "/regularisation/gemma/analyser", "routes": ["/regularisation/gemma/analyser"]}`
- `endpoint:locatif.regularisation_guide` (endpoint) - locatif.regularisation_guide
  - path: `routes/locatif/regularisations.py`
  - meta: `{"blueprint": "locatif", "endpoint": "locatif.regularisation_guide", "function": "regularisation_guide", "methods": ["GET", "POST"], "route": "/regularisation/guide", "routes": ["/regularisation/guide"]}`
- `endpoint:locatif.regularisation_liste` (endpoint) - locatif.regularisation_liste
  - path: `routes/locatif/regularisations.py`
  - meta: `{"blueprint": "locatif", "endpoint": "locatif.regularisation_liste", "function": "regularisation_liste", "methods": ["GET"], "route": "/regularisation", "routes": ["/regularisation"]}`
- `endpoint:locatif.regularisation_notice` (endpoint) - locatif.regularisation_notice
  - path: `routes/locatif/regularisations.py`
  - meta: `{"blueprint": "locatif", "endpoint": "locatif.regularisation_notice", "function": "regularisation_notice", "methods": ["GET"], "route": "/regularisation/<id_reg>/notice", "routes": ["/regularisation/<id_reg>/notice"]}`
- `endpoint:locatif.regularisation_rapprochement` (endpoint) - locatif.regularisation_rapprochement
  - path: `routes/locatif/regularisations.py`
  - meta: `{"blueprint": "locatif", "endpoint": "locatif.regularisation_rapprochement", "function": "regularisation_rapprochement", "methods": ["GET"], "route": "/regularisation/<id_reg>/rapprochement", "routes": ["/regularisation/<id_reg>/rapprochement"]}`
- `endpoint:locatif.regularisation_rapprochement_creer` (endpoint) - locatif.regularisation_rapprochement_creer
  - path: `routes/locatif/regularisations.py`
  - meta: `{"blueprint": "locatif", "endpoint": "locatif.regularisation_rapprochement_creer", "function": "regularisation_rapprochement_creer", "methods": ["POST"], "route": "/regularisation/<id_reg>/rapprochement/creer", "routes": ["/regularisation/<id_reg>/rapprochement/creer"]}`
- `endpoint:locatif.regularisation_rapprochement_ignorer` (endpoint) - locatif.regularisation_rapprochement_ignorer
  - path: `routes/locatif/regularisations.py`
  - meta: `{"blueprint": "locatif", "endpoint": "locatif.regularisation_rapprochement_ignorer", "function": "regularisation_rapprochement_ignorer", "methods": ["POST"], "route": "/regularisation/<id_reg>/rapprochement/ignorer", "routes": ["/regularisation/<id_reg>/rapprochement/ignorer"]}`
- `endpoint:locatif.regularisation_rapprochement_proposer` (endpoint) - locatif.regularisation_rapprochement_proposer
  - path: `routes/locatif/regularisations.py`
  - meta: `{"blueprint": "locatif", "endpoint": "locatif.regularisation_rapprochement_proposer", "function": "regularisation_rapprochement_proposer", "methods": ["POST"], "route": "/regularisation/<id_reg>/rapprochement/proposer", "routes": ["/regularisation/<id_reg>/rapprochement/proposer"]}`
- `endpoint:locatif.regularisation_rapprochement_recalculer` (endpoint) - locatif.regularisation_rapprochement_recalculer
  - path: `routes/locatif/regularisations.py`
  - meta: `{"blueprint": "locatif", "endpoint": "locatif.regularisation_rapprochement_recalculer", "function": "regularisation_rapprochement_recalculer", "methods": ["POST"], "route": "/regularisation/<id_reg>/rapprochement/recalculer", "routes": ["/regularisation/<id_reg>/rapprochement/recalculer"]}`
- `endpoint:locatif.regularisation_rapprochement_supprimer` (endpoint) - locatif.regularisation_rapprochement_supprimer
  - path: `routes/locatif/regularisations.py`
  - meta: `{"blueprint": "locatif", "endpoint": "locatif.regularisation_rapprochement_supprimer", "function": "regularisation_rapprochement_supprimer", "methods": ["POST"], "route": "/regularisation/<id_reg>/rapprochement/<int:id_rappr>/supprimer", "routes": ["/regularisation/<id_reg>/rapprochement/<int:id_rappr>/supprimer"]}`
- `endpoint:locatif.regularisation_rapprochement_valider` (endpoint) - locatif.regularisation_rapprochement_valider
  - path: `routes/locatif/regularisations.py`
  - meta: `{"blueprint": "locatif", "endpoint": "locatif.regularisation_rapprochement_valider", "function": "regularisation_rapprochement_valider", "methods": ["POST"], "route": "/regularisation/<id_reg>/rapprochement/<int:id_rappr>/valider", "routes": ["/regularisation/<id_reg>/rapprochement/<int:id_rappr>/valider"]}`
- `endpoint:locatif.regularisation_supprimer` (endpoint) - locatif.regularisation_supprimer
  - path: `routes/locatif/regularisations.py`
  - meta: `{"blueprint": "locatif", "endpoint": "locatif.regularisation_supprimer", "function": "regularisation_supprimer", "methods": ["POST"], "route": "/regularisation/<id_reg>/supprimer", "routes": ["/regularisation/<id_reg>/supprimer"]}`
- `endpoint:locatif.relance_apercu` (endpoint) - locatif.relance_apercu
  - path: `routes/locatif/relances.py`
  - meta: `{"blueprint": "locatif", "endpoint": "locatif.relance_apercu", "function": "relance_apercu", "methods": ["GET"], "route": "/relances/<id_locataire>", "routes": ["/relances/<id_locataire>"]}`
- `endpoint:locatif.relance_email` (endpoint) - locatif.relance_email
  - path: `routes/locatif/relances.py`
  - meta: `{"blueprint": "locatif", "endpoint": "locatif.relance_email", "function": "relance_email", "methods": ["POST"], "route": "/relances/<id_locataire>/email", "routes": ["/relances/<id_locataire>/email"]}`
- `endpoint:locatif.relance_pdf` (endpoint) - locatif.relance_pdf
  - path: `routes/locatif/relances.py`
  - meta: `{"blueprint": "locatif", "endpoint": "locatif.relance_pdf", "function": "relance_pdf", "methods": ["GET"], "route": "/relances/<id_locataire>/pdf", "routes": ["/relances/<id_locataire>/pdf"]}`
- `endpoint:locatif.relances_liste` (endpoint) - locatif.relances_liste
  - path: `routes/locatif/relances.py`
  - meta: `{"blueprint": "locatif", "endpoint": "locatif.relances_liste", "function": "relances_liste", "methods": ["GET"], "route": "/relances", "routes": ["/relances"]}`
- `endpoint:locatif.renouvellement_appliquer` (endpoint) - locatif.renouvellement_appliquer
  - path: `routes/locatif/revisions.py`
  - meta: `{"blueprint": "locatif", "endpoint": "locatif.renouvellement_appliquer", "function": "renouvellement_appliquer", "methods": ["POST"], "route": "/renouvellement/<id_locataire>/appliquer", "routes": ["/renouvellement/<id_locataire>/appliquer"]}`
- `endpoint:locatif.renouvellement_appliquer_tous` (endpoint) - locatif.renouvellement_appliquer_tous
  - path: `routes/locatif/revisions.py`
  - meta: `{"blueprint": "locatif", "endpoint": "locatif.renouvellement_appliquer_tous", "function": "renouvellement_appliquer_tous", "methods": ["POST"], "route": "/renouvellement/appliquer-tous", "routes": ["/renouvellement/appliquer-tous"]}`
- `endpoint:locatif.renouvellement_baux` (endpoint) - locatif.renouvellement_baux
  - path: `routes/locatif/revisions.py`
  - meta: `{"blueprint": "locatif", "endpoint": "locatif.renouvellement_baux", "function": "renouvellement_baux", "methods": ["GET"], "route": "/renouvellement", "routes": ["/renouvellement"]}`
- `endpoint:locatif.revision_appliquer_new` (endpoint) - locatif.revision_appliquer_new
  - path: `routes/locatif/revisions.py`
  - meta: `{"blueprint": "locatif", "endpoint": "locatif.revision_appliquer_new", "function": "revision_appliquer_new", "methods": ["POST"], "route": "/revision/<id_locataire>/appliquer", "routes": ["/revision/<id_locataire>/appliquer"]}`
- `endpoint:locatif.revision_appliquer_tous` (endpoint) - locatif.revision_appliquer_tous
  - path: `routes/locatif/revisions.py`
  - meta: `{"blueprint": "locatif", "endpoint": "locatif.revision_appliquer_tous", "function": "revision_appliquer_tous", "methods": ["GET", "POST"], "route": "/revision/appliquer-tous", "routes": ["/revision/appliquer-tous"]}`
- `endpoint:locatif.revision_lettre_apercu` (endpoint) - locatif.revision_lettre_apercu
  - path: `routes/locatif/revisions.py`
  - meta: `{"blueprint": "locatif", "endpoint": "locatif.revision_lettre_apercu", "function": "revision_lettre_apercu", "methods": ["GET"], "route": "/revision/<id_locataire>/lettre", "routes": ["/revision/<id_locataire>/lettre"]}`
- `endpoint:locatif.revision_lettre_pdf` (endpoint) - locatif.revision_lettre_pdf
  - path: `routes/locatif/revisions.py`
  - meta: `{"blueprint": "locatif", "endpoint": "locatif.revision_lettre_pdf", "function": "revision_lettre_pdf", "methods": ["GET"], "route": "/revision/<id_locataire>/pdf", "routes": ["/revision/<id_locataire>/pdf"]}`
- `endpoint:locatif.revision_liste` (endpoint) - locatif.revision_liste
  - path: `routes/locatif/revisions.py`
  - meta: `{"blueprint": "locatif", "endpoint": "locatif.revision_liste", "function": "revision_liste", "methods": ["GET"], "route": "/revision", "routes": ["/revision"]}`
- `endpoint:locatif.revision_manuelle` (endpoint) - locatif.revision_manuelle
  - path: `routes/locatif/revisions.py`
  - meta: `{"blueprint": "locatif", "endpoint": "locatif.revision_manuelle", "function": "revision_manuelle", "methods": ["GET", "POST"], "route": "/revision/manuelle", "routes": ["/revision/manuelle"]}`
- `endpoint:locatif.syndic_regularisations` (endpoint) - locatif.syndic_regularisations
  - path: `routes/locatif/regularisations.py`
  - meta: `{"blueprint": "locatif", "endpoint": "syndic_regularisations", "function": "syndic_regularisations", "methods": ["GET"], "route": "/syndics/<id_syndic>/regularisations", "routes": ["/syndics/<id_syndic>/regularisations"]}`
- `endpoint:parametres.archives_liste` (endpoint) - parametres.archives_liste
  - path: `routes/parametres.py`
  - meta: `{"blueprint": "parametres", "endpoint": "parametres.archives_liste", "function": "archives_liste", "methods": ["GET"], "route": "/archives", "routes": ["/archives"]}`
- `endpoint:parametres.archives_restaurer` (endpoint) - parametres.archives_restaurer
  - path: `routes/parametres.py`
  - meta: `{"blueprint": "parametres", "endpoint": "parametres.archives_restaurer", "function": "archives_restaurer", "methods": ["POST"], "route": "/archives/<table>/<id_entite>/restaurer", "routes": ["/archives/<table>/<id_entite>/restaurer"]}`
- `endpoint:parametres.backup` (endpoint) - parametres.backup
  - path: `routes/parametres.py`
  - meta: `{"blueprint": "parametres", "endpoint": "parametres.backup", "function": "backup", "methods": ["GET", "POST"], "route": "/backup", "routes": ["/backup"]}`
- `endpoint:parametres.backup_telecharger` (endpoint) - parametres.backup_telecharger
  - path: `routes/parametres.py`
  - meta: `{"blueprint": "parametres", "endpoint": "parametres.backup_telecharger", "function": "backup_telecharger", "methods": ["GET"], "route": "/backup/telecharger/<nom_fichier>", "routes": ["/backup/telecharger/<nom_fichier>"]}`
- `endpoint:parametres.cartographie_graphe` (endpoint) - parametres.cartographie_graphe
  - path: `routes/parametres.py`
  - meta: `{"blueprint": "parametres", "endpoint": "parametres.cartographie_graphe", "function": "cartographie_graphe", "methods": ["GET"], "route": "/parametres/cartographie", "routes": ["/parametres/cartographie"]}`
- `endpoint:parametres.controle_bascule` (endpoint) - parametres.controle_bascule
  - path: `routes/parametres.py`
  - meta: `{"blueprint": "parametres", "endpoint": "parametres.controle_bascule", "function": "controle_bascule", "methods": ["GET"], "route": "/parametres/controle-bascule", "routes": ["/parametres/controle-bascule"]}`
- `endpoint:parametres.journal_audit_page` (endpoint) - parametres.journal_audit_page
  - path: `routes/parametres.py`
  - meta: `{"blueprint": "parametres", "endpoint": "parametres.journal_audit_page", "function": "journal_audit_page", "methods": ["GET"], "route": "/journal", "routes": ["/journal"]}`
- `endpoint:parametres.journal_purger` (endpoint) - parametres.journal_purger
  - path: `routes/parametres.py`
  - meta: `{"blueprint": "parametres", "endpoint": "parametres.journal_purger", "function": "journal_purger", "methods": ["POST"], "route": "/journal/purger", "routes": ["/journal/purger"]}`
- `endpoint:parametres.modeles_email_liste` (endpoint) - parametres.modeles_email_liste
  - path: `routes/parametres.py`
  - meta: `{"blueprint": "parametres", "endpoint": "parametres.modeles_email_liste", "function": "modeles_email_liste", "methods": ["GET"], "route": "/parametres/emails", "routes": ["/parametres/emails"]}`
- `endpoint:parametres.modeles_email_modifier` (endpoint) - parametres.modeles_email_modifier
  - path: `routes/parametres.py`
  - meta: `{"blueprint": "parametres", "endpoint": "parametres.modeles_email_modifier", "function": "modeles_email_modifier", "methods": ["GET", "POST"], "route": "/parametres/emails/<id_modele>", "routes": ["/parametres/emails/<id_modele>"]}`
- `endpoint:parametres.modeles_email_reinitialiser` (endpoint) - parametres.modeles_email_reinitialiser
  - path: `routes/parametres.py`
  - meta: `{"blueprint": "parametres", "endpoint": "parametres.modeles_email_reinitialiser", "function": "modeles_email_reinitialiser", "methods": ["POST"], "route": "/parametres/emails/<id_modele>/reinitialiser", "routes": ["/parametres/emails/<id_modele>/reinitialiser"]}`
- `endpoint:parametres.ocr_analyser` (endpoint) - parametres.ocr_analyser
  - path: `routes/parametres.py`
  - meta: `{"blueprint": "parametres", "endpoint": "parametres.ocr_analyser", "function": "ocr_analyser", "methods": ["GET", "POST"], "route": "/ocr", "routes": ["/ocr"]}`
- `endpoint:parametres.parametres_api_legifrance` (endpoint) - parametres.parametres_api_legifrance
  - path: `routes/parametres.py`
  - meta: `{"blueprint": "parametres", "endpoint": "parametres.parametres_api_legifrance", "function": "parametres_api_legifrance", "methods": ["GET", "POST"], "route": "/parametres/api-legifrance", "routes": ["/parametres/api-legifrance"]}`
- `endpoint:parametres.parametres_gemma` (endpoint) - parametres.parametres_gemma
  - path: `routes/parametres.py`
  - meta: `{"blueprint": "parametres", "endpoint": "parametres.parametres_gemma", "function": "parametres_gemma", "methods": ["GET", "POST"], "route": "/parametres/gemma", "routes": ["/parametres/gemma"]}`
- `endpoint:parametres.parametres_hub` (endpoint) - parametres.parametres_hub
  - path: `routes/parametres.py`
  - meta: `{"blueprint": "parametres", "endpoint": "parametres.parametres_hub", "function": "parametres_hub", "methods": ["GET"], "route": "/parametres/hub", "routes": ["/parametres/hub"]}`
- `endpoint:parametres.parametres_smtp` (endpoint) - parametres.parametres_smtp
  - path: `routes/parametres.py`
  - meta: `{"blueprint": "parametres", "endpoint": "parametres.parametres_smtp", "function": "parametres_smtp", "methods": ["GET", "POST"], "route": "/parametres", "routes": ["/parametres"]}`
- `endpoint:parametres.saisie_guidee` (endpoint) - parametres.saisie_guidee
  - path: `routes/parametres.py`
  - meta: `{"blueprint": "parametres", "endpoint": "parametres.saisie_guidee", "function": "saisie_guidee", "methods": ["GET"], "route": "/parametres/saisie-guidee", "routes": ["/parametres/saisie-guidee"]}`
- `endpoint:rapprochement.rapprochement` (endpoint) - rapprochement.rapprochement
  - path: `routes/rapprochement.py`
  - meta: `{"blueprint": "rapprochement", "endpoint": "rapprochement.rapprochement", "function": "rapprochement", "methods": ["GET"], "route": "/rapprochement", "routes": ["/rapprochement"]}`
- `endpoint:rapprochement.rapprochement_matcher` (endpoint) - rapprochement.rapprochement_matcher
  - path: `routes/rapprochement.py`
  - meta: `{"blueprint": "rapprochement", "endpoint": "rapprochement_matcher", "function": "rapprochement_matcher", "methods": ["POST"], "route": "/rapprochement/<id_ligne>/matcher", "routes": ["/rapprochement/<id_ligne>/matcher"]}`
- `endpoint:rapprochement.rapprochement_suggestions` (endpoint) - rapprochement.rapprochement_suggestions
  - path: `routes/rapprochement.py`
  - meta: `{"blueprint": "rapprochement", "endpoint": "rapprochement_suggestions", "function": "rapprochement_suggestions", "methods": ["GET"], "route": "/rapprochement/<id_ligne>/suggestions", "routes": ["/rapprochement/<id_ligne>/suggestions"]}`
- `endpoint:rapprochement.rapprochement_supprimer` (endpoint) - rapprochement.rapprochement_supprimer
  - path: `routes/rapprochement.py`
  - meta: `{"blueprint": "rapprochement", "endpoint": "rapprochement.rapprochement_supprimer", "function": "rapprochement_supprimer", "methods": ["POST"], "route": "/rapprochement/<id_ligne>/supprimer", "routes": ["/rapprochement/<id_ligne>/supprimer"]}`
- `endpoint:rapprochement.rapprochement_upload` (endpoint) - rapprochement.rapprochement_upload
  - path: `routes/rapprochement.py`
  - meta: `{"blueprint": "rapprochement", "endpoint": "rapprochement.rapprochement_upload", "function": "rapprochement_upload", "methods": ["POST"], "route": "/rapprochement/upload", "routes": ["/rapprochement/upload"]}`
- `endpoint:recherche_documents.recherche_documents` (endpoint) - recherche_documents.recherche_documents
  - path: `routes/recherche.py`
  - meta: `{"blueprint": "recherche_documents", "endpoint": "recherche_documents.recherche_documents", "function": "recherche_documents", "methods": ["GET"], "route": "/recherche/documents", "routes": ["/recherche/documents"]}`
- `endpoint:sinistres.sinistres_ajouter` (endpoint) - sinistres.sinistres_ajouter
  - path: `routes/sinistres.py`
  - meta: `{"blueprint": "sinistres", "endpoint": "sinistres.sinistres_ajouter", "function": "sinistres_ajouter", "methods": ["GET", "POST"], "route": "/sinistres/ajouter", "routes": ["/sinistres/ajouter"]}`
- `endpoint:sinistres.sinistres_liste` (endpoint) - sinistres.sinistres_liste
  - path: `routes/sinistres.py`
  - meta: `{"blueprint": "sinistres", "endpoint": "sinistres.sinistres_liste", "function": "sinistres_liste", "methods": ["GET"], "route": "/sinistres", "routes": ["/sinistres"]}`
- `endpoint:sinistres.sinistres_modifier` (endpoint) - sinistres.sinistres_modifier
  - path: `routes/sinistres.py`
  - meta: `{"blueprint": "sinistres", "endpoint": "sinistres.sinistres_modifier", "function": "sinistres_modifier", "methods": ["GET", "POST"], "route": "/sinistres/<id_sinistre>/modifier", "routes": ["/sinistres/<id_sinistre>/modifier"]}`
- `endpoint:sinistres.sinistres_supprimer` (endpoint) - sinistres.sinistres_supprimer
  - path: `routes/sinistres.py`
  - meta: `{"blueprint": "sinistres", "endpoint": "sinistres.sinistres_supprimer", "function": "sinistres_supprimer", "methods": ["POST"], "route": "/sinistres/<id_sinistre>/supprimer", "routes": ["/sinistres/<id_sinistre>/supprimer"]}`
- `endpoint:societes.societes_ajouter` (endpoint) - societes.societes_ajouter
  - path: `routes/societes.py`
  - meta: `{"blueprint": "societes", "endpoint": "societes.societes_ajouter", "function": "societes_ajouter", "methods": ["GET", "POST"], "route": "/societes/ajouter", "routes": ["/societes/ajouter"]}`
- `endpoint:societes.societes_associe_enregistrer` (endpoint) - societes.societes_associe_enregistrer
  - path: `routes/societes.py`
  - meta: `{"blueprint": "societes", "endpoint": "societes.societes_associe_enregistrer", "function": "societes_associe_enregistrer", "methods": ["POST"], "route": "/societes/<id_societe>/associes/enregistrer", "routes": ["/societes/<id_societe>/associes/enregistrer"]}`
- `endpoint:societes.societes_associe_supprimer` (endpoint) - societes.societes_associe_supprimer
  - path: `routes/societes.py`
  - meta: `{"blueprint": "societes", "endpoint": "societes.societes_associe_supprimer", "function": "societes_associe_supprimer", "methods": ["POST"], "route": "/societes/<id_societe>/associes/<id_associe>/supprimer", "routes": ["/societes/<id_societe>/associes/<id_associe>/supprimer"]}`
- `endpoint:societes.societes_liste` (endpoint) - societes.societes_liste
  - path: `routes/societes.py`
  - meta: `{"blueprint": "societes", "endpoint": "societes.societes_liste", "function": "societes_liste", "methods": ["GET"], "route": "/societes", "routes": ["/societes"]}`
- `endpoint:societes.societes_modifier` (endpoint) - societes.societes_modifier
  - path: `routes/societes.py`
  - meta: `{"blueprint": "societes", "endpoint": "societes.societes_modifier", "function": "societes_modifier", "methods": ["GET", "POST"], "route": "/societes/<id_societe>/modifier", "routes": ["/societes/<id_societe>/modifier"]}`
- `endpoint:societes.societes_supprimer` (endpoint) - societes.societes_supprimer
  - path: `routes/societes.py`
  - meta: `{"blueprint": "societes", "endpoint": "societes.societes_supprimer", "function": "societes_supprimer", "methods": ["POST"], "route": "/societes/<id_societe>/supprimer", "routes": ["/societes/<id_societe>/supprimer"]}`
- `endpoint:static` (endpoint) - static
  - meta: `{"endpoint": "static", "route": "/static/<path:filename>"}`
- `endpoint:syndics.biens_syndics_delier` (endpoint) - syndics.biens_syndics_delier
  - path: `routes/syndics.py`
  - meta: `{"blueprint": "syndics", "endpoint": "syndics.biens_syndics_delier", "function": "biens_syndics_delier", "methods": ["POST"], "route": "/biens/<id_bien>/syndics/<id_syndic>/delier", "routes": ["/biens/<id_bien>/syndics/<id_syndic>/delier"]}`
- `endpoint:syndics.biens_syndics_lier` (endpoint) - syndics.biens_syndics_lier
  - path: `routes/syndics.py`
  - meta: `{"blueprint": "syndics", "endpoint": "syndics.biens_syndics_lier", "function": "biens_syndics_lier", "methods": ["POST"], "route": "/biens/<id_bien>/syndics/lier", "routes": ["/biens/<id_bien>/syndics/lier"]}`
- `endpoint:syndics.syndic_detail` (endpoint) - syndics.syndic_detail
  - path: `routes/syndics.py`
  - meta: `{"blueprint": "syndics", "endpoint": "syndics.syndic_detail", "function": "syndic_detail", "methods": ["GET"], "route": "/syndics/<id_syndic>", "routes": ["/syndics/<id_syndic>"]}`
- `endpoint:syndics.syndics_ajouter` (endpoint) - syndics.syndics_ajouter
  - path: `routes/syndics.py`
  - meta: `{"blueprint": "syndics", "endpoint": "syndics.syndics_ajouter", "function": "syndics_ajouter", "methods": ["GET", "POST"], "route": "/syndics/ajouter", "routes": ["/syndics/ajouter"]}`
- `endpoint:syndics.syndics_liste` (endpoint) - syndics.syndics_liste
  - path: `routes/syndics.py`
  - meta: `{"blueprint": "syndics", "endpoint": "syndics.syndics_liste", "function": "syndics_liste", "methods": ["GET"], "route": "/syndics", "routes": ["/syndics"]}`
- `endpoint:syndics.syndics_modifier` (endpoint) - syndics.syndics_modifier
  - path: `routes/syndics.py`
  - meta: `{"blueprint": "syndics", "endpoint": "syndics.syndics_modifier", "function": "syndics_modifier", "methods": ["GET", "POST"], "route": "/syndics/<id_syndic>/modifier", "routes": ["/syndics/<id_syndic>/modifier"]}`
- `endpoint:syndics.syndics_supprimer` (endpoint) - syndics.syndics_supprimer
  - path: `routes/syndics.py`
  - meta: `{"blueprint": "syndics", "endpoint": "syndics.syndics_supprimer", "function": "syndics_supprimer", "methods": ["POST"], "route": "/syndics/<id_syndic>/supprimer", "routes": ["/syndics/<id_syndic>/supprimer"]}`
- `endpoint:travaux.travaux_ajouter` (endpoint) - travaux.travaux_ajouter
  - path: `routes/travaux.py`
  - meta: `{"blueprint": "travaux", "endpoint": "travaux.travaux_ajouter", "function": "travaux_ajouter", "methods": ["GET", "POST"], "route": "/travaux/ajouter", "routes": ["/travaux/ajouter"]}`
- `endpoint:travaux.travaux_liste` (endpoint) - travaux.travaux_liste
  - path: `routes/travaux.py`
  - meta: `{"blueprint": "travaux", "endpoint": "travaux.travaux_liste", "function": "travaux_liste", "methods": ["GET"], "route": "/travaux", "routes": ["/travaux"]}`
- `endpoint:travaux.travaux_modifier` (endpoint) - travaux.travaux_modifier
  - path: `routes/travaux.py`
  - meta: `{"blueprint": "travaux", "endpoint": "travaux.travaux_modifier", "function": "travaux_modifier", "methods": ["GET", "POST"], "route": "/travaux/<id_travaux>/modifier", "routes": ["/travaux/<id_travaux>/modifier"]}`
- `endpoint:travaux.travaux_supprimer` (endpoint) - travaux.travaux_supprimer
  - path: `routes/travaux.py`
  - meta: `{"blueprint": "travaux", "endpoint": "travaux.travaux_supprimer", "function": "travaux_supprimer", "methods": ["POST"], "route": "/travaux/<id_travaux>/supprimer", "routes": ["/travaux/<id_travaux>/supprimer"]}`
- `service:ocr_service` (service) - ocr_service
  - path: `ocr_service.py`
  - meta: `{"module": "ocr_service"}`
- `service:pdf_service` (service) - pdf_service
  - path: `pdf_service.py`
  - meta: `{"module": "pdf_service"}`
- `service:services.alimentation_pre_comptabilite` (service) - services.alimentation_pre_comptabilite
  - path: `services/alimentation_pre_comptabilite.py`
  - meta: `{"module": "services.alimentation_pre_comptabilite"}`
- `service:services.bootstrap_ollama` (service) - services.bootstrap_ollama
  - path: `services/bootstrap_ollama.py`
  - meta: `{"module": "services.bootstrap_ollama"}`
- `service:services.cache_ia` (service) - services.cache_ia
  - path: `services/cache_ia.py`
  - meta: `{"module": "services.cache_ia"}`
- `service:services.cartographie_graphe` (service) - services.cartographie_graphe
  - path: `services/cartographie_graphe.py`
  - meta: `{"module": "services.cartographie_graphe"}`
- `service:services.checklist_documents` (service) - services.checklist_documents
  - path: `services/checklist_documents.py`
  - meta: `{"module": "services.checklist_documents"}`
- `service:services.cockpit_pre_comptabilite` (service) - services.cockpit_pre_comptabilite
  - path: `services/cockpit_pre_comptabilite.py`
  - meta: `{"module": "services.cockpit_pre_comptabilite"}`
- `service:services.comptabilite_alertes` (service) - services.comptabilite_alertes
  - path: `services/comptabilite_alertes.py`
  - meta: `{"module": "services.comptabilite_alertes"}`
- `service:services.comptabilite_categorisation` (service) - services.comptabilite_categorisation
  - path: `services/comptabilite_categorisation.py`
  - meta: `{"module": "services.comptabilite_categorisation"}`
- `service:services.comptabilite_controle` (service) - services.comptabilite_controle
  - path: `services/comptabilite_controle.py`
  - meta: `{"module": "services.comptabilite_controle"}`
- `service:services.comptes_exercices` (service) - services.comptes_exercices
  - path: `services/comptes_exercices.py`
  - meta: `{"module": "services.comptes_exercices"}`
- `service:services.controle_bascule` (service) - services.controle_bascule
  - path: `services/controle_bascule.py`
  - meta: `{"module": "services.controle_bascule"}`
- `service:services.controle_relationnel_documents` (service) - services.controle_relationnel_documents
  - path: `services/controle_relationnel_documents.py`
  - meta: `{"module": "services.controle_relationnel_documents"}`
- `service:services.detection_ecarts` (service) - services.detection_ecarts
  - path: `services/detection_ecarts.py`
  - meta: `{"module": "services.detection_ecarts"}`
- `service:services.dossier_legal` (service) - services.dossier_legal
  - path: `services/dossier_legal.py`
  - meta: `{"module": "services.dossier_legal"}`
- `service:services.export_dossier` (service) - services.export_dossier
  - path: `services/export_dossier.py`
  - meta: `{"module": "services.export_dossier"}`
- `service:services.garde_fou_db` (service) - services.garde_fou_db
  - path: `services/garde_fou_db.py`
  - meta: `{"module": "services.garde_fou_db"}`
- `service:services.gemma_client` (service) - services.gemma_client
  - path: `services/gemma_client.py`
  - meta: `{"module": "services.gemma_client"}`
- `service:services.gemma_import_client` (service) - services.gemma_import_client
  - path: `services/gemma_import_client.py`
  - meta: `{"module": "services.gemma_import_client"}`
- `service:services.gestion_deleguee_synthese` (service) - services.gestion_deleguee_synthese
  - path: `services/gestion_deleguee_synthese.py`
  - meta: `{"module": "services.gestion_deleguee_synthese"}`
- `service:services.ocr_cascade` (service) - services.ocr_cascade
  - path: `services/ocr_cascade.py`
  - meta: `{"module": "services.ocr_cascade"}`
- `service:services.paddleocr_client` (service) - services.paddleocr_client
  - path: `services/paddleocr_client.py`
  - meta: `{"module": "services.paddleocr_client"}`
- `service:services.preparation_fiscale_assistee` (service) - services.preparation_fiscale_assistee
  - path: `services/preparation_fiscale_assistee.py`
  - meta: `{"module": "services.preparation_fiscale_assistee"}`
- `service:services.qif_import` (service) - services.qif_import
  - path: `services/qif_import.py`
  - meta: `{"module": "services.qif_import"}`
- `service:services.rapprochement_engine` (service) - services.rapprochement_engine
  - path: `services/rapprochement_engine.py`
  - meta: `{"module": "services.rapprochement_engine"}`
- `service:services.rapprochement_propositions` (service) - services.rapprochement_propositions
  - path: `services/rapprochement_propositions.py`
  - meta: `{"module": "services.rapprochement_propositions"}`
- `service:services.regles_pre_comptabilite` (service) - services.regles_pre_comptabilite
  - path: `services/regles_pre_comptabilite.py`
  - meta: `{"module": "services.regles_pre_comptabilite"}`
- `service:services.saisie_guidee` (service) - services.saisie_guidee
  - path: `services/saisie_guidee.py`
  - meta: `{"module": "services.saisie_guidee"}`
- `service:services.scan_detector` (service) - services.scan_detector
  - path: `services/scan_detector.py`
  - meta: `{"module": "services.scan_detector"}`
- `table:actions_contentieux` (table) - actions_contentieux
  - meta: `{"table": "actions_contentieux"}`
- `table:amortissements` (table) - amortissements
  - meta: `{"table": "amortissements"}`
- `table:artisans` (table) - artisans
  - meta: `{"table": "artisans"}`
- `table:associes` (table) - associes
  - meta: `{"table": "associes"}`
- `table:baux` (table) - baux
  - meta: `{"table": "baux"}`
- `table:bien_gestionnaires` (table) - bien_gestionnaires
  - meta: `{"table": "bien_gestionnaires"}`
- `table:bien_syndics` (table) - bien_syndics
  - meta: `{"table": "bien_syndics"}`
- `table:biens` (table) - biens
  - meta: `{"table": "biens"}`
- `table:cache_extraction_ia` (table) - cache_extraction_ia
  - meta: `{"table": "cache_extraction_ia"}`
- `table:categories_comptables` (table) - categories_comptables
  - meta: `{"table": "categories_comptables"}`
- `table:checklist_conge` (table) - checklist_conge
  - meta: `{"table": "checklist_conge"}`
- `table:communications` (table) - communications
  - meta: `{"table": "communications"}`
- `table:comptes_bancaires` (table) - comptes_bancaires
  - meta: `{"table": "comptes_bancaires"}`
- `table:contentieux` (table) - contentieux
  - meta: `{"table": "contentieux"}`
- `table:depenses` (table) - depenses
  - meta: `{"table": "depenses"}`
- `table:document_biens` (table) - document_biens
  - meta: `{"table": "document_biens"}`
- `table:document_locataires` (table) - document_locataires
  - meta: `{"table": "document_locataires"}`
- `table:documents` (table) - documents
  - meta: `{"table": "documents"}`
- `table:documents_flux` (table) - documents_flux
  - meta: `{"table": "documents_flux"}`
- `table:documents_locataire` (table) - documents_locataire
  - meta: `{"table": "documents_locataire"}`
- `table:documents_obligatoires_par_usage` (table) - documents_obligatoires_par_usage
  - meta: `{"table": "documents_obligatoires_par_usage"}`
- `table:edl_elements` (table) - edl_elements
  - meta: `{"table": "edl_elements"}`
- `table:edl_pieces` (table) - edl_pieces
  - meta: `{"table": "edl_pieces"}`
- `table:entretien_bien` (table) - entretien_bien
  - meta: `{"table": "entretien_bien"}`
- `table:etats_lieux` (table) - etats_lieux
  - meta: `{"table": "etats_lieux"}`
- `table:exercices_comptables` (table) - exercices_comptables
  - meta: `{"table": "exercices_comptables"}`
- `table:flux_financiers` (table) - flux_financiers
  - meta: `{"table": "flux_financiers"}`
- `table:flux_paiements_details` (table) - flux_paiements_details
  - meta: `{"table": "flux_paiements_details"}`
- `table:gemma_corrections_historique` (table) - gemma_corrections_historique
  - meta: `{"table": "gemma_corrections_historique"}`
- `table:gestionnaires` (table) - gestionnaires
  - meta: `{"table": "gestionnaires"}`
- `table:historique_occupation` (table) - historique_occupation
  - meta: `{"table": "historique_occupation"}`
- `table:historique_revisions` (table) - historique_revisions
  - meta: `{"table": "historique_revisions"}`
- `table:indices_ilc_ilat` (table) - indices_ilc_ilat
  - meta: `{"table": "indices_ilc_ilat"}`
- `table:indices_irl` (table) - indices_irl
  - meta: `{"table": "indices_irl"}`
- `table:journal_audit` (table) - journal_audit
  - meta: `{"table": "journal_audit"}`
- `table:locataires` (table) - locataires
  - meta: `{"table": "locataires"}`
- `table:modeles_courrier` (table) - modeles_courrier
  - meta: `{"table": "modeles_courrier"}`
- `table:modeles_email` (table) - modeles_email
  - meta: `{"table": "modeles_email"}`
- `table:parametres` (table) - parametres
  - meta: `{"table": "parametres"}`
- `table:photos_bien` (table) - photos_bien
  - meta: `{"table": "photos_bien"}`
- `table:quittances_importees` (table) - quittances_importees
  - meta: `{"table": "quittances_importees"}`
- `table:rapprochements` (table) - rapprochements
  - meta: `{"table": "rapprochements"}`
- `table:regles_pre_comptabilite` (table) - regles_pre_comptabilite
  - meta: `{"table": "regles_pre_comptabilite"}`
- `table:regularisation_lignes` (table) - regularisation_lignes
  - meta: `{"table": "regularisation_lignes"}`
- `table:regularisations_charges` (table) - regularisations_charges
  - meta: `{"table": "regularisations_charges"}`
- `table:releve_bancaire` (table) - releve_bancaire
  - meta: `{"table": "releve_bancaire"}`
- `table:restitutions_dg` (table) - restitutions_dg
  - meta: `{"table": "restitutions_dg"}`
- `table:restitutions_dg_new` (table) - restitutions_dg_new
  - meta: `{"table": "restitutions_dg_new"}`
- `table:rss_alertes` (table) - rss_alertes
  - meta: `{"table": "rss_alertes"}`
- `table:sinistres` (table) - sinistres
  - meta: `{"table": "sinistres"}`
- `table:societes` (table) - societes
  - meta: `{"table": "societes"}`
- `table:syndics` (table) - syndics
  - meta: `{"table": "syndics"}`
- `table:textes_juridiques` (table) - textes_juridiques
  - meta: `{"table": "textes_juridiques"}`
- `table:travaux` (table) - travaux
  - meta: `{"table": "travaux"}`
- `table:versements_gestionnaire` (table) - versements_gestionnaire
  - meta: `{"table": "versements_gestionnaire"}`
- `template:templates/404.html` (template) - 404.html
  - path: `templates/404.html`
  - meta: `{"template": "404.html"}`
- `template:templates/500.html` (template) - 500.html
  - path: `templates/500.html`
  - meta: `{"template": "500.html"}`
- `template:templates/_alertes_bien_tab.html` (template) - _alertes_bien_tab.html
  - path: `templates/_alertes_bien_tab.html`
  - meta: `{"template": "_alertes_bien_tab.html"}`
- `template:templates/_bandeau_ia_statut.html` (template) - _bandeau_ia_statut.html
  - path: `templates/_bandeau_ia_statut.html`
  - meta: `{"template": "_bandeau_ia_statut.html"}`
- `template:templates/_controle_relationnel_documents.html` (template) - _controle_relationnel_documents.html
  - path: `templates/_controle_relationnel_documents.html`
  - meta: `{"template": "_controle_relationnel_documents.html"}`
- `template:templates/_documents_niveau3_tab.html` (template) - _documents_niveau3_tab.html
  - path: `templates/_documents_niveau3_tab.html`
  - meta: `{"template": "_documents_niveau3_tab.html"}`
- `template:templates/_documents_widget.html` (template) - _documents_widget.html
  - path: `templates/_documents_widget.html`
  - meta: `{"template": "_documents_widget.html"}`
- `template:templates/_export_dossier_synthese_pdf.html` (template) - _export_dossier_synthese_pdf.html
  - path: `templates/_export_dossier_synthese_pdf.html`
  - meta: `{"template": "_export_dossier_synthese_pdf.html"}`
- `template:templates/_pagination.html` (template) - _pagination.html
  - path: `templates/_pagination.html`
  - meta: `{"template": "_pagination.html"}`
- `template:templates/_qr_footer.html` (template) - _qr_footer.html
  - path: `templates/_qr_footer.html`
  - meta: `{"template": "_qr_footer.html"}`
- `template:templates/_recherche.html` (template) - _recherche.html
  - path: `templates/_recherche.html`
  - meta: `{"template": "_recherche.html"}`
- `template:templates/acte_reconduction_tacite_apercu.html` (template) - acte_reconduction_tacite_apercu.html
  - path: `templates/acte_reconduction_tacite_apercu.html`
  - meta: `{"template": "acte_reconduction_tacite_apercu.html"}`
- `template:templates/alertes.html` (template) - alertes.html
  - path: `templates/alertes.html`
  - meta: `{"template": "alertes.html"}`
- `template:templates/alertes_bail.html` (template) - alertes_bail.html
  - path: `templates/alertes_bail.html`
  - meta: `{"template": "alertes_bail.html"}`
- `template:templates/archives.html` (template) - archives.html
  - path: `templates/archives.html`
  - meta: `{"template": "archives.html"}`
- `template:templates/artisans_form.html` (template) - artisans_form.html
  - path: `templates/artisans_form.html`
  - meta: `{"template": "artisans_form.html"}`
- `template:templates/artisans_liste.html` (template) - artisans_liste.html
  - path: `templates/artisans_liste.html`
  - meta: `{"template": "artisans_liste.html"}`
- `template:templates/avis_apercu.html` (template) - avis_apercu.html
  - path: `templates/avis_apercu.html`
  - meta: `{"template": "avis_apercu.html"}`
- `template:templates/avis_envoyer_mois.html` (template) - avis_envoyer_mois.html
  - path: `templates/avis_envoyer_mois.html`
  - meta: `{"template": "avis_envoyer_mois.html"}`
- `template:templates/avis_liste.html` (template) - avis_liste.html
  - path: `templates/avis_liste.html`
  - meta: `{"template": "avis_liste.html"}`
- `template:templates/backup.html` (template) - backup.html
  - path: `templates/backup.html`
  - meta: `{"template": "backup.html"}`
- `template:templates/bail_apercu.html` (template) - bail_apercu.html
  - path: `templates/bail_apercu.html`
  - meta: `{"template": "bail_apercu.html"}`
- `template:templates/bail_import_form.html` (template) - bail_import_form.html
  - path: `templates/bail_import_form.html`
  - meta: `{"template": "bail_import_form.html"}`
- `template:templates/bail_modifier_brouillon.html` (template) - bail_modifier_brouillon.html
  - path: `templates/bail_modifier_brouillon.html`
  - meta: `{"template": "bail_modifier_brouillon.html"}`
- `template:templates/bail_renouveler.html` (template) - bail_renouveler.html
  - path: `templates/bail_renouveler.html`
  - meta: `{"template": "bail_renouveler.html"}`
- `template:templates/base.html` (template) - base.html
  - path: `templates/base.html`
  - meta: `{"template": "base.html"}`
- `template:templates/baux_global.html` (template) - baux_global.html
  - path: `templates/baux_global.html`
  - meta: `{"template": "baux_global.html"}`
- `template:templates/baux_liste.html` (template) - baux_liste.html
  - path: `templates/baux_liste.html`
  - meta: `{"template": "baux_liste.html"}`
- `template:templates/bien_amortissement.html` (template) - bien_amortissement.html
  - path: `templates/bien_amortissement.html`
  - meta: `{"template": "bien_amortissement.html"}`
- `template:templates/bien_checklist_documents.html` (template) - bien_checklist_documents.html
  - path: `templates/bien_checklist_documents.html`
  - meta: `{"template": "bien_checklist_documents.html"}`
- `template:templates/bien_entretien.html` (template) - bien_entretien.html
  - path: `templates/bien_entretien.html`
  - meta: `{"template": "bien_entretien.html"}`
- `template:templates/bien_historique.html` (template) - bien_historique.html
  - path: `templates/bien_historique.html`
  - meta: `{"template": "bien_historique.html"}`
- `template:templates/bien_photos.html` (template) - bien_photos.html
  - path: `templates/bien_photos.html`
  - meta: `{"template": "bien_photos.html"}`
- `template:templates/biens_form.html` (template) - biens_form.html
  - path: `templates/biens_form.html`
  - meta: `{"template": "biens_form.html"}`
- `template:templates/biens_liste.html` (template) - biens_liste.html
  - path: `templates/biens_liste.html`
  - meta: `{"template": "biens_liste.html"}`
- `template:templates/biens_timeline.html` (template) - biens_timeline.html
  - path: `templates/biens_timeline.html`
  - meta: `{"template": "biens_timeline.html"}`
- `template:templates/cartographie_graphe.html` (template) - cartographie_graphe.html
  - path: `templates/cartographie_graphe.html`
  - meta: `{"template": "cartographie_graphe.html"}`
- `template:templates/categories_comptables.html` (template) - categories_comptables.html
  - path: `templates/categories_comptables.html`
  - meta: `{"template": "categories_comptables.html"}`
- `template:templates/communication_form.html` (template) - communication_form.html
  - path: `templates/communication_form.html`
  - meta: `{"template": "communication_form.html"}`
- `template:templates/communications_liste.html` (template) - communications_liste.html
  - path: `templates/communications_liste.html`
  - meta: `{"template": "communications_liste.html"}`
- `template:templates/comptabilite_alertes.html` (template) - comptabilite_alertes.html
  - path: `templates/comptabilite_alertes.html`
  - meta: `{"template": "comptabilite_alertes.html"}`
- `template:templates/comptabilite_bien.html` (template) - comptabilite_bien.html
  - path: `templates/comptabilite_bien.html`
  - meta: `{"template": "comptabilite_bien.html"}`
- `template:templates/comptabilite_bien_hub.html` (template) - comptabilite_bien_hub.html
  - path: `templates/comptabilite_bien_hub.html`
  - meta: `{"template": "comptabilite_bien_hub.html"}`
- `template:templates/comptabilite_cockpit.html` (template) - comptabilite_cockpit.html
  - path: `templates/comptabilite_cockpit.html`
  - meta: `{"template": "comptabilite_cockpit.html"}`
- `template:templates/comptabilite_controle.html` (template) - comptabilite_controle.html
  - path: `templates/comptabilite_controle.html`
  - meta: `{"template": "comptabilite_controle.html"}`
- `template:templates/comptabilite_dashboard.html` (template) - comptabilite_dashboard.html
  - path: `templates/comptabilite_dashboard.html`
  - meta: `{"template": "comptabilite_dashboard.html"}`
- `template:templates/comptabilite_entite_hub.html` (template) - comptabilite_entite_hub.html
  - path: `templates/comptabilite_entite_hub.html`
  - meta: `{"template": "comptabilite_entite_hub.html"}`
- `template:templates/comptabilite_rapprochements_liste.html` (template) - comptabilite_rapprochements_liste.html
  - path: `templates/comptabilite_rapprochements_liste.html`
  - meta: `{"template": "comptabilite_rapprochements_liste.html"}`
- `template:templates/comptabilite_socle.html` (template) - comptabilite_socle.html
  - path: `templates/comptabilite_socle.html`
  - meta: `{"template": "comptabilite_socle.html"}`
- `template:templates/conge_detail.html` (template) - conge_detail.html
  - path: `templates/conge_detail.html`
  - meta: `{"template": "conge_detail.html"}`
- `template:templates/conges_liste.html` (template) - conges_liste.html
  - path: `templates/conges_liste.html`
  - meta: `{"template": "conges_liste.html"}`
- `template:templates/contentieux_detail.html` (template) - contentieux_detail.html
  - path: `templates/contentieux_detail.html`
  - meta: `{"template": "contentieux_detail.html"}`
- `template:templates/contentieux_liste.html` (template) - contentieux_liste.html
  - path: `templates/contentieux_liste.html`
  - meta: `{"template": "contentieux_liste.html"}`
- `template:templates/controle_bascule.html` (template) - controle_bascule.html
  - path: `templates/controle_bascule.html`
  - meta: `{"template": "controle_bascule.html"}`
- `template:templates/depense_form.html` (template) - depense_form.html
  - path: `templates/depense_form.html`
  - meta: `{"template": "depense_form.html"}`
- `template:templates/depenses_liste.html` (template) - depenses_liste.html
  - path: `templates/depenses_liste.html`
  - meta: `{"template": "depenses_liste.html"}`
- `template:templates/dg_lettre_restitution.html` (template) - dg_lettre_restitution.html
  - path: `templates/dg_lettre_restitution.html`
  - meta: `{"template": "dg_lettre_restitution.html"}`
- `template:templates/dg_liste.html` (template) - dg_liste.html
  - path: `templates/dg_liste.html`
  - meta: `{"template": "dg_liste.html"}`
- `template:templates/dg_restitution_apercu.html` (template) - dg_restitution_apercu.html
  - path: `templates/dg_restitution_apercu.html`
  - meta: `{"template": "dg_restitution_apercu.html"}`
- `template:templates/dg_restitution_form.html` (template) - dg_restitution_form.html
  - path: `templates/dg_restitution_form.html`
  - meta: `{"template": "dg_restitution_form.html"}`
- `template:templates/documents_archivage.html` (template) - documents_archivage.html
  - path: `templates/documents_archivage.html`
  - meta: `{"template": "documents_archivage.html"}`
- `template:templates/documents_form.html` (template) - documents_form.html
  - path: `templates/documents_form.html`
  - meta: `{"template": "documents_form.html"}`
- `template:templates/documents_import_formulaire.html` (template) - documents_import_formulaire.html
  - path: `templates/documents_import_formulaire.html`
  - meta: `{"template": "documents_import_formulaire.html"}`
- `template:templates/documents_import_preview.html` (template) - documents_import_preview.html
  - path: `templates/documents_import_preview.html`
  - meta: `{"template": "documents_import_preview.html"}`
- `template:templates/documents_liste.html` (template) - documents_liste.html
  - path: `templates/documents_liste.html`
  - meta: `{"template": "documents_liste.html"}`
- `template:templates/documents_sans_date.html` (template) - documents_sans_date.html
  - path: `templates/documents_sans_date.html`
  - meta: `{"template": "documents_sans_date.html"}`
- `template:templates/echeances.html` (template) - echeances.html
  - path: `templates/echeances.html`
  - meta: `{"template": "echeances.html"}`
- `template:templates/echeancier.html` (template) - echeancier.html
  - path: `templates/echeancier.html`
  - meta: `{"template": "echeancier.html"}`
- `template:templates/edl_comparaison.html` (template) - edl_comparaison.html
  - path: `templates/edl_comparaison.html`
  - meta: `{"template": "edl_comparaison.html"}`
- `template:templates/edl_detail.html` (template) - edl_detail.html
  - path: `templates/edl_detail.html`
  - meta: `{"template": "edl_detail.html"}`
- `template:templates/edl_liste.html` (template) - edl_liste.html
  - path: `templates/edl_liste.html`
  - meta: `{"template": "edl_liste.html"}`
- `template:templates/edl_nouveau.html` (template) - edl_nouveau.html
  - path: `templates/edl_nouveau.html`
  - meta: `{"template": "edl_nouveau.html"}`
- `template:templates/export.html` (template) - export.html
  - path: `templates/export.html`
  - meta: `{"template": "export.html"}`
- `template:templates/fiscal_2072.html` (template) - fiscal_2072.html
  - path: `templates/fiscal_2072.html`
  - meta: `{"template": "fiscal_2072.html"}`
- `template:templates/fiscal_2072_attestation.html` (template) - fiscal_2072_attestation.html
  - path: `templates/fiscal_2072_attestation.html`
  - meta: `{"template": "fiscal_2072_attestation.html"}`
- `template:templates/fiscal_2072_choix.html` (template) - fiscal_2072_choix.html
  - path: `templates/fiscal_2072_choix.html`
  - meta: `{"template": "fiscal_2072_choix.html"}`
- `template:templates/fiscal_consolidee.html` (template) - fiscal_consolidee.html
  - path: `templates/fiscal_consolidee.html`
  - meta: `{"template": "fiscal_consolidee.html"}`
- `template:templates/fiscal_hub.html` (template) - fiscal_hub.html
  - path: `templates/fiscal_hub.html`
  - meta: `{"template": "fiscal_hub.html"}`
- `template:templates/fiscal_preparation.html` (template) - fiscal_preparation.html
  - path: `templates/fiscal_preparation.html`
  - meta: `{"template": "fiscal_preparation.html"}`
- `template:templates/fiscal_synthese.html` (template) - fiscal_synthese.html
  - path: `templates/fiscal_synthese.html`
  - meta: `{"template": "fiscal_synthese.html"}`
- `template:templates/flux_form.html` (template) - flux_form.html
  - path: `templates/flux_form.html`
  - meta: `{"template": "flux_form.html"}`
- `template:templates/flux_generer.html` (template) - flux_generer.html
  - path: `templates/flux_generer.html`
  - meta: `{"template": "flux_generer.html"}`
- `template:templates/flux_liste.html` (template) - flux_liste.html
  - path: `templates/flux_liste.html`
  - meta: `{"template": "flux_liste.html"}`
- `template:templates/flux_paiement.html` (template) - flux_paiement.html
  - path: `templates/flux_paiement.html`
  - meta: `{"template": "flux_paiement.html"}`
- `template:templates/gestion_deleguee_synthese.html` (template) - gestion_deleguee_synthese.html
  - path: `templates/gestion_deleguee_synthese.html`
  - meta: `{"template": "gestion_deleguee_synthese.html"}`
- `template:templates/gestionnaire_detail.html` (template) - gestionnaire_detail.html
  - path: `templates/gestionnaire_detail.html`
  - meta: `{"template": "gestionnaire_detail.html"}`
- `template:templates/gestionnaires_form.html` (template) - gestionnaires_form.html
  - path: `templates/gestionnaires_form.html`
  - meta: `{"template": "gestionnaires_form.html"}`
- `template:templates/gestionnaires_liste.html` (template) - gestionnaires_liste.html
  - path: `templates/gestionnaires_liste.html`
  - meta: `{"template": "gestionnaires_liste.html"}`
- `template:templates/import.html` (template) - import.html
  - path: `templates/import.html`
  - meta: `{"template": "import.html"}`
- `template:templates/index.html` (template) - index.html
  - path: `templates/index.html`
  - meta: `{"template": "index.html"}`
- `template:templates/indices_commerciaux.html` (template) - indices_commerciaux.html
  - path: `templates/indices_commerciaux.html`
  - meta: `{"template": "indices_commerciaux.html"}`
- `template:templates/indices_hub.html` (template) - indices_hub.html
  - path: `templates/indices_hub.html`
  - meta: `{"template": "indices_hub.html"}`
- `template:templates/indices_irl.html` (template) - indices_irl.html
  - path: `templates/indices_irl.html`
  - meta: `{"template": "indices_irl.html"}`
- `template:templates/journal_audit.html` (template) - journal_audit.html
  - path: `templates/journal_audit.html`
  - meta: `{"template": "journal_audit.html"}`
- `template:templates/locataire_dossier_legal.html` (template) - locataire_dossier_legal.html
  - path: `templates/locataire_dossier_legal.html`
  - meta: `{"template": "locataire_dossier_legal.html"}`
- `template:templates/locataire_sortie.html` (template) - locataire_sortie.html
  - path: `templates/locataire_sortie.html`
  - meta: `{"template": "locataire_sortie.html"}`
- `template:templates/locataire_sortie_bilan.html` (template) - locataire_sortie_bilan.html
  - path: `templates/locataire_sortie_bilan.html`
  - meta: `{"template": "locataire_sortie_bilan.html"}`
- `template:templates/locataire_sortie_bilan_pdf.html` (template) - locataire_sortie_bilan_pdf.html
  - path: `templates/locataire_sortie_bilan_pdf.html`
  - meta: `{"template": "locataire_sortie_bilan_pdf.html"}`
- `template:templates/locataires_form.html` (template) - locataires_form.html
  - path: `templates/locataires_form.html`
  - meta: `{"template": "locataires_form.html"}`
- `template:templates/locataires_liste.html` (template) - locataires_liste.html
  - path: `templates/locataires_liste.html`
  - meta: `{"template": "locataires_liste.html"}`
- `template:templates/modeles_email_form.html` (template) - modeles_email_form.html
  - path: `templates/modeles_email_form.html`
  - meta: `{"template": "modeles_email_form.html"}`
- `template:templates/modeles_email_liste.html` (template) - modeles_email_liste.html
  - path: `templates/modeles_email_liste.html`
  - meta: `{"template": "modeles_email_liste.html"}`
- `template:templates/ocr.html` (template) - ocr.html
  - path: `templates/ocr.html`
  - meta: `{"template": "ocr.html"}`
- `template:templates/parametres_api_legifrance.html` (template) - parametres_api_legifrance.html
  - path: `templates/parametres_api_legifrance.html`
  - meta: `{"template": "parametres_api_legifrance.html"}`
- `template:templates/parametres_gemma.html` (template) - parametres_gemma.html
  - path: `templates/parametres_gemma.html`
  - meta: `{"template": "parametres_gemma.html"}`
- `template:templates/parametres_hub.html` (template) - parametres_hub.html
  - path: `templates/parametres_hub.html`
  - meta: `{"template": "parametres_hub.html"}`
- `template:templates/parametres_smtp.html` (template) - parametres_smtp.html
  - path: `templates/parametres_smtp.html`
  - meta: `{"template": "parametres_smtp.html"}`
- `template:templates/quittance_apercu.html` (template) - quittance_apercu.html
  - path: `templates/quittance_apercu.html`
  - meta: `{"template": "quittance_apercu.html"}`
- `template:templates/quittance_envoyer.html` (template) - quittance_envoyer.html
  - path: `templates/quittance_envoyer.html`
  - meta: `{"template": "quittance_envoyer.html"}`
- `template:templates/quittance_importee_form.html` (template) - quittance_importee_form.html
  - path: `templates/quittance_importee_form.html`
  - meta: `{"template": "quittance_importee_form.html"}`
- `template:templates/quittance_pdf.html` (template) - quittance_pdf.html
  - path: `templates/quittance_pdf.html`
  - meta: `{"template": "quittance_pdf.html"}`
- `template:templates/quittance_trimestrielle.html` (template) - quittance_trimestrielle.html
  - path: `templates/quittance_trimestrielle.html`
  - meta: `{"template": "quittance_trimestrielle.html"}`
- `template:templates/quittances_envoyer_mois.html` (template) - quittances_envoyer_mois.html
  - path: `templates/quittances_envoyer_mois.html`
  - meta: `{"template": "quittances_envoyer_mois.html"}`
- `template:templates/quittances_liste.html` (template) - quittances_liste.html
  - path: `templates/quittances_liste.html`
  - meta: `{"template": "quittances_liste.html"}`
- `template:templates/rapport_mensuel_pdf.html` (template) - rapport_mensuel_pdf.html
  - path: `templates/rapport_mensuel_pdf.html`
  - meta: `{"template": "rapport_mensuel_pdf.html"}`
- `template:templates/rapports.html` (template) - rapports.html
  - path: `templates/rapports.html`
  - meta: `{"template": "rapports.html"}`
- `template:templates/rapprochement.html` (template) - rapprochement.html
  - path: `templates/rapprochement.html`
  - meta: `{"template": "rapprochement.html"}`
- `template:templates/rapprochement_generique.html` (template) - rapprochement_generique.html
  - path: `templates/rapprochement_generique.html`
  - meta: `{"template": "rapprochement_generique.html"}`
- `template:templates/recherche.html` (template) - recherche.html
  - path: `templates/recherche.html`
  - meta: `{"template": "recherche.html"}`
- `template:templates/recherche_documents.html` (template) - recherche_documents.html
  - path: `templates/recherche_documents.html`
  - meta: `{"template": "recherche_documents.html"}`
- `template:templates/regularisation_decompte_locataire_pdf.html` (template) - regularisation_decompte_locataire_pdf.html
  - path: `templates/regularisation_decompte_locataire_pdf.html`
  - meta: `{"template": "regularisation_decompte_locataire_pdf.html"}`
- `template:templates/regularisation_form.html` (template) - regularisation_form.html
  - path: `templates/regularisation_form.html`
  - meta: `{"template": "regularisation_form.html"}`
- `template:templates/regularisation_guide.html` (template) - regularisation_guide.html
  - path: `templates/regularisation_guide.html`
  - meta: `{"template": "regularisation_guide.html"}`
- `template:templates/regularisation_liste.html` (template) - regularisation_liste.html
  - path: `templates/regularisation_liste.html`
  - meta: `{"template": "regularisation_liste.html"}`
- `template:templates/regularisation_notice.html` (template) - regularisation_notice.html
  - path: `templates/regularisation_notice.html`
  - meta: `{"template": "regularisation_notice.html"}`
- `template:templates/regularisation_rapprochement.html` (template) - regularisation_rapprochement.html
  - path: `templates/regularisation_rapprochement.html`
  - meta: `{"template": "regularisation_rapprochement.html"}`
- `template:templates/relance_apercu.html` (template) - relance_apercu.html
  - path: `templates/relance_apercu.html`
  - meta: `{"template": "relance_apercu.html"}`
- `template:templates/relance_pdf.html` (template) - relance_pdf.html
  - path: `templates/relance_pdf.html`
  - meta: `{"template": "relance_pdf.html"}`
- `template:templates/relances_liste.html` (template) - relances_liste.html
  - path: `templates/relances_liste.html`
  - meta: `{"template": "relances_liste.html"}`
- `template:templates/renouvellement_baux.html` (template) - renouvellement_baux.html
  - path: `templates/renouvellement_baux.html`
  - meta: `{"template": "renouvellement_baux.html"}`
- `template:templates/rentabilite_liste.html` (template) - rentabilite_liste.html
  - path: `templates/rentabilite_liste.html`
  - meta: `{"template": "rentabilite_liste.html"}`
- `template:templates/revision_appliquer_tous.html` (template) - revision_appliquer_tous.html
  - path: `templates/revision_appliquer_tous.html`
  - meta: `{"template": "revision_appliquer_tous.html"}`
- `template:templates/revision_historique.html` (template) - revision_historique.html
  - path: `templates/revision_historique.html`
  - meta: `{"template": "revision_historique.html"}`
- `template:templates/revision_lettre.html` (template) - revision_lettre.html
  - path: `templates/revision_lettre.html`
  - meta: `{"template": "revision_lettre.html"}`
- `template:templates/revision_liste.html` (template) - revision_liste.html
  - path: `templates/revision_liste.html`
  - meta: `{"template": "revision_liste.html"}`
- `template:templates/revision_manuelle.html` (template) - revision_manuelle.html
  - path: `templates/revision_manuelle.html`
  - meta: `{"template": "revision_manuelle.html"}`
- `template:templates/saisie_guidee.html` (template) - saisie_guidee.html
  - path: `templates/saisie_guidee.html`
  - meta: `{"template": "saisie_guidee.html"}`
- `template:templates/sinistres_form.html` (template) - sinistres_form.html
  - path: `templates/sinistres_form.html`
  - meta: `{"template": "sinistres_form.html"}`
- `template:templates/sinistres_liste.html` (template) - sinistres_liste.html
  - path: `templates/sinistres_liste.html`
  - meta: `{"template": "sinistres_liste.html"}`
- `template:templates/societes_form.html` (template) - societes_form.html
  - path: `templates/societes_form.html`
  - meta: `{"template": "societes_form.html"}`
- `template:templates/societes_liste.html` (template) - societes_liste.html
  - path: `templates/societes_liste.html`
  - meta: `{"template": "societes_liste.html"}`
- `template:templates/syndic_detail.html` (template) - syndic_detail.html
  - path: `templates/syndic_detail.html`
  - meta: `{"template": "syndic_detail.html"}`
- `template:templates/syndics_form.html` (template) - syndics_form.html
  - path: `templates/syndics_form.html`
  - meta: `{"template": "syndics_form.html"}`
- `template:templates/syndics_liste.html` (template) - syndics_liste.html
  - path: `templates/syndics_liste.html`
  - meta: `{"template": "syndics_liste.html"}`
- `template:templates/texte_juridique_detail.html` (template) - texte_juridique_detail.html
  - path: `templates/texte_juridique_detail.html`
  - meta: `{"template": "texte_juridique_detail.html"}`
- `template:templates/texte_juridique_form.html` (template) - texte_juridique_form.html
  - path: `templates/texte_juridique_form.html`
  - meta: `{"template": "texte_juridique_form.html"}`
- `template:templates/textes_juridiques_liste.html` (template) - textes_juridiques_liste.html
  - path: `templates/textes_juridiques_liste.html`
  - meta: `{"template": "textes_juridiques_liste.html"}`
- `template:templates/travaux_form.html` (template) - travaux_form.html
  - path: `templates/travaux_form.html`
  - meta: `{"template": "travaux_form.html"}`
- `template:templates/travaux_liste.html` (template) - travaux_liste.html
  - path: `templates/travaux_liste.html`
  - meta: `{"template": "travaux_liste.html"}`
- `template:templates/tresorerie.html` (template) - tresorerie.html
  - path: `templates/tresorerie.html`
  - meta: `{"template": "tresorerie.html"}`
- `template:templates/verifier_document.html` (template) - verifier_document.html
  - path: `templates/verifier_document.html`
  - meta: `{"template": "verifier_document.html"}`
- `template:templates/versement_gestionnaire_form.html` (template) - versement_gestionnaire_form.html
  - path: `templates/versement_gestionnaire_form.html`
  - meta: `{"template": "versement_gestionnaire_form.html"}`

## Liens

- `blueprint:api_ia` -> `endpoint:api_ia.ia_statut` [blueprint_endpoint]  (expose)
- `blueprint:artisans` -> `endpoint:artisans.artisans_ajouter` [blueprint_endpoint]  (expose)
- `blueprint:artisans` -> `endpoint:artisans.artisans_intervention` [blueprint_endpoint]  (expose)
- `blueprint:artisans` -> `endpoint:artisans.artisans_liste` [blueprint_endpoint]  (expose)
- `blueprint:artisans` -> `endpoint:artisans.artisans_modifier` [blueprint_endpoint]  (expose)
- `blueprint:artisans` -> `endpoint:artisans.artisans_supprimer` [blueprint_endpoint]  (expose)
- `blueprint:baux` -> `endpoint:baux.acte_reconduction_tacite_apercu` [blueprint_endpoint]  (expose)
- `blueprint:baux` -> `endpoint:baux.acte_reconduction_tacite_enregistrer` [blueprint_endpoint]  (expose)
- `blueprint:baux` -> `endpoint:baux.acte_reconduction_tacite_telecharger` [blueprint_endpoint]  (expose)
- `blueprint:baux` -> `endpoint:baux.bail_apercu` [blueprint_endpoint]  (expose)
- `blueprint:baux` -> `endpoint:baux.bail_archiver` [blueprint_endpoint]  (expose)
- `blueprint:baux` -> `endpoint:baux.bail_modifier` [blueprint_endpoint]  (expose)
- `blueprint:baux` -> `endpoint:baux.bail_renouveler` [blueprint_endpoint]  (expose)
- `blueprint:baux` -> `endpoint:baux.bail_signer` [blueprint_endpoint]  (expose)
- `blueprint:baux` -> `endpoint:baux.bail_supprimer` [blueprint_endpoint]  (expose)
- `blueprint:baux` -> `endpoint:baux.bail_telecharger` [blueprint_endpoint]  (expose)
- `blueprint:baux` -> `endpoint:baux.bail_upload_fichier` [blueprint_endpoint]  (expose)
- `blueprint:baux` -> `endpoint:baux.bail_voir_fichier` [blueprint_endpoint]  (expose)
- `blueprint:baux` -> `endpoint:baux.baux_apercu_ephemere` [blueprint_endpoint]  (expose)
- `blueprint:baux` -> `endpoint:baux.baux_enregistrer_brouillon` [blueprint_endpoint]  (expose)
- `blueprint:baux` -> `endpoint:baux.baux_generer` [blueprint_endpoint]  (expose)
- `blueprint:baux` -> `endpoint:baux.baux_global` [blueprint_endpoint]  (expose)
- `blueprint:baux` -> `endpoint:baux.baux_importer` [blueprint_endpoint]  (expose)
- `blueprint:baux` -> `endpoint:baux.baux_liste` [blueprint_endpoint]  (expose)
- `blueprint:baux` -> `endpoint:baux.baux_telecharger_ephemere` [blueprint_endpoint]  (expose)
- `blueprint:biens` -> `endpoint:biens.bien_amortissement` [blueprint_endpoint]  (expose)
- `blueprint:biens` -> `endpoint:biens.bien_amortissement_init` [blueprint_endpoint]  (expose)
- `blueprint:biens` -> `endpoint:biens.bien_checklist_documents` [blueprint_endpoint]  (expose)
- `blueprint:biens` -> `endpoint:biens.bien_entretien` [blueprint_endpoint]  (expose)
- `blueprint:biens` -> `endpoint:biens.bien_entretien_ajouter` [blueprint_endpoint]  (expose)
- `blueprint:biens` -> `endpoint:biens.bien_entretien_fait` [blueprint_endpoint]  (expose)
- `blueprint:biens` -> `endpoint:biens.bien_entretien_supprimer` [blueprint_endpoint]  (expose)
- `blueprint:biens` -> `endpoint:biens.bien_exporter_dossier` [blueprint_endpoint]  (expose)
- `blueprint:biens` -> `endpoint:biens.bien_historique` [blueprint_endpoint]  (expose)
- `blueprint:biens` -> `endpoint:biens.bien_photo_afficher` [blueprint_endpoint]  (expose)
- `blueprint:biens` -> `endpoint:biens.bien_photo_modifier` [blueprint_endpoint]  (expose)
- `blueprint:biens` -> `endpoint:biens.bien_photo_supprimer` [blueprint_endpoint]  (expose)
- `blueprint:biens` -> `endpoint:biens.bien_photos` [blueprint_endpoint]  (expose)
- `blueprint:biens` -> `endpoint:biens.bien_photos_upload` [blueprint_endpoint]  (expose)
- `blueprint:biens` -> `endpoint:biens.bien_timeline` [blueprint_endpoint]  (expose)
- `blueprint:biens` -> `endpoint:biens.biens_ajouter` [blueprint_endpoint]  (expose)
- `blueprint:biens` -> `endpoint:biens.biens_liste` [blueprint_endpoint]  (expose)
- `blueprint:biens` -> `endpoint:biens.biens_modifier` [blueprint_endpoint]  (expose)
- `blueprint:biens` -> `endpoint:biens.biens_supprimer` [blueprint_endpoint]  (expose)
- `blueprint:communications` -> `endpoint:communications.communication_ajouter` [blueprint_endpoint]  (expose)
- `blueprint:communications` -> `endpoint:communications.communication_supprimer` [blueprint_endpoint]  (expose)
- `blueprint:communications` -> `endpoint:communications.communications_liste` [blueprint_endpoint]  (expose)
- `blueprint:comptabilite` -> `endpoint:comptabilite.alertes` [blueprint_endpoint]  (expose)
- `blueprint:comptabilite` -> `endpoint:comptabilite.alias_rapprochement_regul_pluriel` [blueprint_endpoint]  (expose)
- `blueprint:comptabilite` -> `endpoint:comptabilite.categories_comptables_lecture` [blueprint_endpoint]  (expose)
- `blueprint:comptabilite` -> `endpoint:comptabilite.cockpit_appliquer_suggestion_releve_bancaire` [blueprint_endpoint]  (expose)
- `blueprint:comptabilite` -> `endpoint:comptabilite.cockpit_pre_comptabilite` [blueprint_endpoint]  (expose)
- `blueprint:comptabilite` -> `endpoint:comptabilite.cockpit_pre_comptabilite_hub` [blueprint_endpoint]  (expose)
- `blueprint:comptabilite` -> `endpoint:comptabilite.cockpit_rattacher_releve_bancaire` [blueprint_endpoint]  (expose)
- `blueprint:comptabilite` -> `endpoint:comptabilite.comptabilite_controle_export_csv` [blueprint_endpoint]  (expose)
- `blueprint:comptabilite` -> `endpoint:comptabilite.comptabilite_controle_vue` [blueprint_endpoint]  (expose)
- `blueprint:comptabilite` -> `endpoint:comptabilite.dashboard` [blueprint_endpoint]  (expose)
- `blueprint:comptabilite` -> `endpoint:comptabilite.rapprochement_generique_creer` [blueprint_endpoint]  (expose)
- `blueprint:comptabilite` -> `endpoint:comptabilite.rapprochement_generique_proposer` [blueprint_endpoint]  (expose)
- `blueprint:comptabilite` -> `endpoint:comptabilite.rapprochement_generique_supprimer` [blueprint_endpoint]  (expose)
- `blueprint:comptabilite` -> `endpoint:comptabilite.rapprochement_generique_vue` [blueprint_endpoint]  (expose)
- `blueprint:comptabilite` -> `endpoint:comptabilite.rapprochements_liste` [blueprint_endpoint]  (expose)
- `blueprint:comptabilite` -> `endpoint:comptabilite.socle_comptes_exercices` [blueprint_endpoint]  (expose)
- `blueprint:comptabilite` -> `endpoint:comptabilite.socle_initialiser_2026` [blueprint_endpoint]  (expose)
- `blueprint:comptabilite` -> `endpoint:comptabilite.socle_modifier_exercice` [blueprint_endpoint]  (expose)
- `blueprint:comptabilite` -> `endpoint:comptabilite.vue_bien` [blueprint_endpoint]  (expose)
- `blueprint:comptabilite` -> `endpoint:comptabilite.vue_bien_hub` [blueprint_endpoint]  (expose)
- `blueprint:comptabilite` -> `endpoint:comptabilite.vue_entite` [blueprint_endpoint]  (expose)
- `blueprint:comptabilite` -> `endpoint:comptabilite.vue_entite_hub` [blueprint_endpoint]  (expose)
- `blueprint:dashboard` -> `endpoint:dashboard.alertes_echeancier` [blueprint_endpoint]  (expose)
- `blueprint:dashboard` -> `endpoint:dashboard.alertes_page` [blueprint_endpoint]  (expose)
- `blueprint:dashboard` -> `endpoint:dashboard.echeances` [blueprint_endpoint]  (expose)
- `blueprint:dashboard` -> `endpoint:dashboard.export_excel` [blueprint_endpoint]  (expose)
- `blueprint:dashboard` -> `endpoint:dashboard.export_page` [blueprint_endpoint]  (expose)
- `blueprint:dashboard` -> `endpoint:dashboard.import_acemoney` [blueprint_endpoint]  (expose)
- `blueprint:dashboard` -> `endpoint:dashboard.import_excel` [blueprint_endpoint]  (expose)
- `blueprint:dashboard` -> `endpoint:dashboard.import_qif` [blueprint_endpoint]  (expose)
- `blueprint:dashboard` -> `endpoint:dashboard.import_template` [blueprint_endpoint]  (expose)
- `blueprint:dashboard` -> `endpoint:dashboard.index` [blueprint_endpoint]  (expose)
- `blueprint:dashboard` -> `endpoint:dashboard.recherche` [blueprint_endpoint]  (expose)
- `blueprint:dashboard` -> `endpoint:dashboard.tresorerie` [blueprint_endpoint]  (expose)
- `blueprint:depenses` -> `endpoint:depenses.depense_ajouter` [blueprint_endpoint]  (expose)
- `blueprint:depenses` -> `endpoint:depenses.depense_modifier` [blueprint_endpoint]  (expose)
- `blueprint:depenses` -> `endpoint:depenses.depense_supprimer` [blueprint_endpoint]  (expose)
- `blueprint:depenses` -> `endpoint:depenses.depenses_liste` [blueprint_endpoint]  (expose)
- `blueprint:documents` -> `endpoint:documents.documents_ajouter` [blueprint_endpoint]  (expose)
- `blueprint:documents` -> `endpoint:documents.documents_analyser_gemma` [blueprint_endpoint]  (expose)
- `blueprint:documents` -> `endpoint:documents.documents_apercu_niveau3` [blueprint_endpoint]  (expose)
- `blueprint:documents` -> `endpoint:documents.documents_archivage` [blueprint_endpoint]  (expose)
- `blueprint:documents` -> `endpoint:documents.documents_archiver_multiple` [blueprint_endpoint]  (expose)
- `blueprint:documents` -> `endpoint:documents.documents_archiver_prudent` [blueprint_endpoint]  (expose)
- `blueprint:documents` -> `endpoint:documents.documents_definir_annee` [blueprint_endpoint]  (expose)
- `blueprint:documents` -> `endpoint:documents.documents_delier_locataire` [blueprint_endpoint]  (expose)
- `blueprint:documents` -> `endpoint:documents.documents_desarchiver` [blueprint_endpoint]  (expose)
- `blueprint:documents` -> `endpoint:documents.documents_desarchiver_prudent` [blueprint_endpoint]  (expose)
- `blueprint:documents` -> `endpoint:documents.documents_importer_analyser` [blueprint_endpoint]  (expose)
- `blueprint:documents` -> `endpoint:documents.documents_importer_formulaire` [blueprint_endpoint]  (expose)
- `blueprint:documents` -> `endpoint:documents.documents_importer_preview` [blueprint_endpoint]  (expose)
- `blueprint:documents` -> `endpoint:documents.documents_importer_preview_fichier` [blueprint_endpoint]  (expose)
- `blueprint:documents` -> `endpoint:documents.documents_importer_sauvegarder` [blueprint_endpoint]  (expose)
- `blueprint:documents` -> `endpoint:documents.documents_liste` [blueprint_endpoint]  (expose)
- `blueprint:documents` -> `endpoint:documents.documents_modifier` [blueprint_endpoint]  (expose)
- `blueprint:documents` -> `endpoint:documents.documents_rattacher_locataire` [blueprint_endpoint]  (expose)
- `blueprint:documents` -> `endpoint:documents.documents_sans_date` [blueprint_endpoint]  (expose)
- `blueprint:documents` -> `endpoint:documents.documents_supprimer` [blueprint_endpoint]  (expose)
- `blueprint:documents` -> `endpoint:documents.documents_telecharger` [blueprint_endpoint]  (expose)
- `blueprint:documents` -> `endpoint:documents.documents_telecharger_niveau3` [blueprint_endpoint]  (expose)
- `blueprint:edl` -> `endpoint:edl.edl_comparer` [blueprint_endpoint]  (expose)
- `blueprint:edl` -> `endpoint:edl.edl_detail` [blueprint_endpoint]  (expose)
- `blueprint:edl` -> `endpoint:edl.edl_liste` [blueprint_endpoint]  (expose)
- `blueprint:edl` -> `endpoint:edl.edl_nouveau` [blueprint_endpoint]  (expose)
- `blueprint:edl` -> `endpoint:edl.edl_valider` [blueprint_endpoint]  (expose)
- `blueprint:edl` -> `endpoint:edl.telecharger_document_edl` [blueprint_endpoint]  (expose)
- `blueprint:fiscal` -> `endpoint:fiscal.fiscal_2072` [blueprint_endpoint]  (expose)
- `blueprint:fiscal` -> `endpoint:fiscal.fiscal_2072_attestation` [blueprint_endpoint]  (expose)
- `blueprint:fiscal` -> `endpoint:fiscal.fiscal_2072_choix` [blueprint_endpoint]  (expose)
- `blueprint:fiscal` -> `endpoint:fiscal.fiscal_consolidee` [blueprint_endpoint]  (expose)
- `blueprint:fiscal` -> `endpoint:fiscal.fiscal_export` [blueprint_endpoint]  (expose)
- `blueprint:fiscal` -> `endpoint:fiscal.fiscal_hub` [blueprint_endpoint]  (expose)
- `blueprint:fiscal` -> `endpoint:fiscal.fiscal_preparation` [blueprint_endpoint]  (expose)
- `blueprint:fiscal` -> `endpoint:fiscal.fiscal_preparation_export` [blueprint_endpoint]  (expose)
- `blueprint:fiscal` -> `endpoint:fiscal.fiscal_synthese` [blueprint_endpoint]  (expose)
- `blueprint:fiscal` -> `endpoint:fiscal.rentabilite_liste` [blueprint_endpoint]  (expose)
- `blueprint:flux` -> `endpoint:flux.flux_ajouter` [blueprint_endpoint]  (expose)
- `blueprint:flux` -> `endpoint:flux.flux_derapprocher` [blueprint_endpoint]  (expose)
- `blueprint:flux` -> `endpoint:flux.flux_enregistrer_paiement` [blueprint_endpoint]  (expose)
- `blueprint:flux` -> `endpoint:flux.flux_generer` [blueprint_endpoint]  (expose)
- `blueprint:flux` -> `endpoint:flux.flux_liste` [blueprint_endpoint]  (expose)
- `blueprint:flux` -> `endpoint:flux.flux_marquer_paye` [blueprint_endpoint]  (expose)
- `blueprint:flux` -> `endpoint:flux.flux_modifier` [blueprint_endpoint]  (expose)
- `blueprint:flux` -> `endpoint:flux.flux_supprimer` [blueprint_endpoint]  (expose)
- `blueprint:flux` -> `endpoint:flux.gestion_deleguee_synthese` [blueprint_endpoint]  (expose)
- `blueprint:flux` -> `endpoint:flux.quittance_apercu` [blueprint_endpoint]  (expose)
- `blueprint:flux` -> `endpoint:flux.quittance_envoyer` [blueprint_endpoint]  (expose)
- `blueprint:flux` -> `endpoint:flux.quittance_importee_fichier` [blueprint_endpoint]  (expose)
- `blueprint:flux` -> `endpoint:flux.quittance_importee_form` [blueprint_endpoint]  (expose)
- `blueprint:flux` -> `endpoint:flux.quittance_importee_supprimer` [blueprint_endpoint]  (expose)
- `blueprint:flux` -> `endpoint:flux.quittance_pdf` [blueprint_endpoint]  (expose)
- `blueprint:flux` -> `endpoint:flux.quittance_trimestrielle` [blueprint_endpoint]  (expose)
- `blueprint:flux` -> `endpoint:flux.quittance_trimestrielle_pdf` [blueprint_endpoint]  (expose)
- `blueprint:flux` -> `endpoint:flux.quittances_envoyer_mois` [blueprint_endpoint]  (expose)
- `blueprint:flux` -> `endpoint:flux.quittances_liste` [blueprint_endpoint]  (expose)
- `blueprint:flux` -> `endpoint:flux.supprimer_document_flux` [blueprint_endpoint]  (expose)
- `blueprint:flux` -> `endpoint:flux.telecharger_document_flux` [blueprint_endpoint]  (expose)
- `blueprint:flux` -> `endpoint:flux.versement_gestionnaire_modifier` [blueprint_endpoint]  (expose)
- `blueprint:flux` -> `endpoint:flux.versement_gestionnaire_nouveau` [blueprint_endpoint]  (expose)
- `blueprint:flux` -> `endpoint:flux.versement_gestionnaire_supprimer` [blueprint_endpoint]  (expose)
- `blueprint:gestionnaires` -> `endpoint:gestionnaires.biens_gestionnaires_delier` [blueprint_endpoint]  (expose)
- `blueprint:gestionnaires` -> `endpoint:gestionnaires.biens_gestionnaires_lier` [blueprint_endpoint]  (expose)
- `blueprint:gestionnaires` -> `endpoint:gestionnaires.gestionnaire_detail` [blueprint_endpoint]  (expose)
- `blueprint:gestionnaires` -> `endpoint:gestionnaires.gestionnaires_ajouter` [blueprint_endpoint]  (expose)
- `blueprint:gestionnaires` -> `endpoint:gestionnaires.gestionnaires_liste` [blueprint_endpoint]  (expose)
- `blueprint:gestionnaires` -> `endpoint:gestionnaires.gestionnaires_modifier` [blueprint_endpoint]  (expose)
- `blueprint:gestionnaires` -> `endpoint:gestionnaires.gestionnaires_supprimer` [blueprint_endpoint]  (expose)
- `blueprint:juridique` -> `endpoint:juridique.indices_hub` [blueprint_endpoint]  (expose)
- `blueprint:juridique` -> `endpoint:juridique.indices_irl` [blueprint_endpoint]  (expose)
- `blueprint:juridique` -> `endpoint:juridique.indices_liste` [blueprint_endpoint]  (expose)
- `blueprint:juridique` -> `endpoint:juridique.rss_alerte_marquer_traite` [blueprint_endpoint]  (expose)
- `blueprint:juridique` -> `endpoint:juridique.texte_juridique_abroger` [blueprint_endpoint]  (expose)
- `blueprint:juridique` -> `endpoint:juridique.texte_juridique_ajouter` [blueprint_endpoint]  (expose)
- `blueprint:juridique` -> `endpoint:juridique.texte_juridique_consulter_api` [blueprint_endpoint]  (expose)
- `blueprint:juridique` -> `endpoint:juridique.texte_juridique_marquer_traite` [blueprint_endpoint]  (expose)
- `blueprint:juridique` -> `endpoint:juridique.texte_juridique_marquer_verifie_mensuel` [blueprint_endpoint]  (expose)
- `blueprint:juridique` -> `endpoint:juridique.texte_juridique_modifier` [blueprint_endpoint]  (expose)
- `blueprint:juridique` -> `endpoint:juridique.texte_juridique_supprimer` [blueprint_endpoint]  (expose)
- `blueprint:juridique` -> `endpoint:juridique.textes_juridiques_initialiser` [blueprint_endpoint]  (expose)
- `blueprint:juridique` -> `endpoint:juridique.textes_juridiques_liste` [blueprint_endpoint]  (expose)
- `blueprint:juridique` -> `endpoint:juridique.textes_juridiques_verifier` [blueprint_endpoint]  (expose)
- `blueprint:locataires` -> `endpoint:locataires.locataire_dossier_legal` [blueprint_endpoint]  (expose)
- `blueprint:locataires` -> `endpoint:locataires.locataire_sortie` [blueprint_endpoint]  (expose)
- `blueprint:locataires` -> `endpoint:locataires.locataire_sortie_bilan` [blueprint_endpoint]  (expose)
- `blueprint:locataires` -> `endpoint:locataires.locataire_sortie_bilan_pdf` [blueprint_endpoint]  (expose)
- `blueprint:locataires` -> `endpoint:locataires.locataires_ajouter` [blueprint_endpoint]  (expose)
- `blueprint:locataires` -> `endpoint:locataires.locataires_liste` [blueprint_endpoint]  (expose)
- `blueprint:locataires` -> `endpoint:locataires.locataires_modifier` [blueprint_endpoint]  (expose)
- `blueprint:locataires` -> `endpoint:locataires.locataires_supprimer` [blueprint_endpoint]  (expose)
- `blueprint:locataires` -> `endpoint:locataires.telecharger_document_locataire` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.alertes_bail` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.alertes_bail_desactiver` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.alertes_bail_email` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.avis_apercu` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.avis_envoyer_email` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.avis_envoyer_mois` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.avis_liste` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.avis_pdf` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.conge_detail` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.conge_toggle_checklist` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.conges_liste` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.contentieux_ajouter_action` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.contentieux_clore` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.contentieux_detail` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.contentieux_escalader` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.contentieux_liste` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.dg_lettre_restitution` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.dg_lettre_restitution_pdf` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.dg_liste` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.dg_restitution` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.dg_restitution_apercu` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.dg_restitution_pdf` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.gestionnaire_regularisations` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.indice_commercial_ajouter` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.indice_commercial_supprimer` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.indices_commerciaux_liste` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.ouvrir_contentieux_route` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.rapport_mensuel_pdf` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.rapports_liste` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.regularisation_ajouter` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.regularisation_auto_fill_tiers` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.regularisation_charges_auto` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.regularisation_decompte_pdf` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.regularisation_gemma_analyser` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.regularisation_guide` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.regularisation_liste` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.regularisation_notice` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.regularisation_rapprochement` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.regularisation_rapprochement_creer` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.regularisation_rapprochement_ignorer` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.regularisation_rapprochement_proposer` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.regularisation_rapprochement_recalculer` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.regularisation_rapprochement_supprimer` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.regularisation_rapprochement_valider` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.regularisation_supprimer` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.relance_apercu` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.relance_email` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.relance_pdf` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.relances_liste` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.renouvellement_appliquer` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.renouvellement_appliquer_tous` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.renouvellement_baux` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.revision_appliquer_new` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.revision_appliquer_tous` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.revision_lettre_apercu` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.revision_lettre_pdf` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.revision_liste` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.revision_manuelle` [blueprint_endpoint]  (expose)
- `blueprint:locatif` -> `endpoint:locatif.syndic_regularisations` [blueprint_endpoint]  (expose)
- `blueprint:parametres` -> `endpoint:parametres.archives_liste` [blueprint_endpoint]  (expose)
- `blueprint:parametres` -> `endpoint:parametres.archives_restaurer` [blueprint_endpoint]  (expose)
- `blueprint:parametres` -> `endpoint:parametres.backup` [blueprint_endpoint]  (expose)
- `blueprint:parametres` -> `endpoint:parametres.backup_telecharger` [blueprint_endpoint]  (expose)
- `blueprint:parametres` -> `endpoint:parametres.cartographie_graphe` [blueprint_endpoint]  (expose)
- `blueprint:parametres` -> `endpoint:parametres.controle_bascule` [blueprint_endpoint]  (expose)
- `blueprint:parametres` -> `endpoint:parametres.journal_audit_page` [blueprint_endpoint]  (expose)
- `blueprint:parametres` -> `endpoint:parametres.journal_purger` [blueprint_endpoint]  (expose)
- `blueprint:parametres` -> `endpoint:parametres.modeles_email_liste` [blueprint_endpoint]  (expose)
- `blueprint:parametres` -> `endpoint:parametres.modeles_email_modifier` [blueprint_endpoint]  (expose)
- `blueprint:parametres` -> `endpoint:parametres.modeles_email_reinitialiser` [blueprint_endpoint]  (expose)
- `blueprint:parametres` -> `endpoint:parametres.ocr_analyser` [blueprint_endpoint]  (expose)
- `blueprint:parametres` -> `endpoint:parametres.parametres_api_legifrance` [blueprint_endpoint]  (expose)
- `blueprint:parametres` -> `endpoint:parametres.parametres_gemma` [blueprint_endpoint]  (expose)
- `blueprint:parametres` -> `endpoint:parametres.parametres_hub` [blueprint_endpoint]  (expose)
- `blueprint:parametres` -> `endpoint:parametres.parametres_smtp` [blueprint_endpoint]  (expose)
- `blueprint:parametres` -> `endpoint:parametres.saisie_guidee` [blueprint_endpoint]  (expose)
- `blueprint:rapprochement` -> `endpoint:rapprochement.rapprochement` [blueprint_endpoint]  (expose)
- `blueprint:rapprochement` -> `endpoint:rapprochement.rapprochement_matcher` [blueprint_endpoint]  (expose)
- `blueprint:rapprochement` -> `endpoint:rapprochement.rapprochement_suggestions` [blueprint_endpoint]  (expose)
- `blueprint:rapprochement` -> `endpoint:rapprochement.rapprochement_supprimer` [blueprint_endpoint]  (expose)
- `blueprint:rapprochement` -> `endpoint:rapprochement.rapprochement_upload` [blueprint_endpoint]  (expose)
- `blueprint:recherche_documents` -> `endpoint:recherche_documents.recherche_documents` [blueprint_endpoint]  (expose)
- `blueprint:sinistres` -> `endpoint:sinistres.sinistres_ajouter` [blueprint_endpoint]  (expose)
- `blueprint:sinistres` -> `endpoint:sinistres.sinistres_liste` [blueprint_endpoint]  (expose)
- `blueprint:sinistres` -> `endpoint:sinistres.sinistres_modifier` [blueprint_endpoint]  (expose)
- `blueprint:sinistres` -> `endpoint:sinistres.sinistres_supprimer` [blueprint_endpoint]  (expose)
- `blueprint:societes` -> `endpoint:societes.societes_ajouter` [blueprint_endpoint]  (expose)
- `blueprint:societes` -> `endpoint:societes.societes_associe_enregistrer` [blueprint_endpoint]  (expose)
- `blueprint:societes` -> `endpoint:societes.societes_associe_supprimer` [blueprint_endpoint]  (expose)
- `blueprint:societes` -> `endpoint:societes.societes_liste` [blueprint_endpoint]  (expose)
- `blueprint:societes` -> `endpoint:societes.societes_modifier` [blueprint_endpoint]  (expose)
- `blueprint:societes` -> `endpoint:societes.societes_supprimer` [blueprint_endpoint]  (expose)
- `blueprint:syndics` -> `endpoint:syndics.biens_syndics_delier` [blueprint_endpoint]  (expose)
- `blueprint:syndics` -> `endpoint:syndics.biens_syndics_lier` [blueprint_endpoint]  (expose)
- `blueprint:syndics` -> `endpoint:syndics.syndic_detail` [blueprint_endpoint]  (expose)
- `blueprint:syndics` -> `endpoint:syndics.syndics_ajouter` [blueprint_endpoint]  (expose)
- `blueprint:syndics` -> `endpoint:syndics.syndics_liste` [blueprint_endpoint]  (expose)
- `blueprint:syndics` -> `endpoint:syndics.syndics_modifier` [blueprint_endpoint]  (expose)
- `blueprint:syndics` -> `endpoint:syndics.syndics_supprimer` [blueprint_endpoint]  (expose)
- `blueprint:travaux` -> `endpoint:travaux.travaux_ajouter` [blueprint_endpoint]  (expose)
- `blueprint:travaux` -> `endpoint:travaux.travaux_liste` [blueprint_endpoint]  (expose)
- `blueprint:travaux` -> `endpoint:travaux.travaux_modifier` [blueprint_endpoint]  (expose)
- `blueprint:travaux` -> `endpoint:travaux.travaux_supprimer` [blueprint_endpoint]  (expose)
- `endpoint:artisans.artisans_ajouter` -> `endpoint:.artisans_liste` [endpoint_endpoint]  (redirect)
- `endpoint:artisans.artisans_ajouter` -> `template:templates/artisans_form.html` [endpoint_template]  (render_template)
- `endpoint:artisans.artisans_intervention` -> `endpoint:.artisans_liste` [endpoint_endpoint]  (redirect)
- `endpoint:artisans.artisans_liste` -> `template:templates/artisans_liste.html` [endpoint_template]  (render_template)
- `endpoint:artisans.artisans_modifier` -> `endpoint:.artisans_liste` [endpoint_endpoint]  (redirect)
- `endpoint:artisans.artisans_modifier` -> `template:templates/artisans_form.html` [endpoint_template]  (render_template)
- `endpoint:artisans.artisans_supprimer` -> `endpoint:.artisans_liste` [endpoint_endpoint]  (redirect)
- `endpoint:baux.acte_reconduction_tacite_apercu` -> `endpoint:locataires.locataires_modifier` [endpoint_endpoint]  (redirect)
- `endpoint:baux.acte_reconduction_tacite_apercu` -> `template:templates/acte_reconduction_tacite_apercu.html` [endpoint_template]  (render_template)
- `endpoint:baux.acte_reconduction_tacite_enregistrer` -> `endpoint:locataires.locataires_modifier` [endpoint_endpoint]  (redirect)
- `endpoint:baux.acte_reconduction_tacite_telecharger` -> `endpoint:locataires.locataires_modifier` [endpoint_endpoint]  (redirect)
- `endpoint:baux.bail_apercu` -> `template:templates/bail_apercu.html` [endpoint_template]  (render_template)
- `endpoint:baux.bail_archiver` -> `endpoint:baux.baux_liste` [endpoint_endpoint]  (redirect)
- `endpoint:baux.bail_modifier` -> `endpoint:baux.baux_liste` [endpoint_endpoint]  (redirect)
- `endpoint:baux.bail_modifier` -> `template:templates/bail_modifier_brouillon.html` [endpoint_template]  (render_template)
- `endpoint:baux.bail_renouveler` -> `endpoint:baux.baux_liste` [endpoint_endpoint]  (redirect)
- `endpoint:baux.bail_renouveler` -> `template:templates/bail_renouveler.html` [endpoint_template]  (render_template)
- `endpoint:baux.bail_signer` -> `endpoint:baux.baux_liste` [endpoint_endpoint]  (redirect)
- `endpoint:baux.bail_supprimer` -> `endpoint:baux.baux_liste` [endpoint_endpoint]  (redirect)
- `endpoint:baux.bail_telecharger` -> `endpoint:dashboard.index` [endpoint_endpoint]  (redirect)
- `endpoint:baux.bail_upload_fichier` -> `endpoint:baux.baux_liste` [endpoint_endpoint]  (redirect)
- `endpoint:baux.bail_voir_fichier` -> `endpoint:baux.baux_liste` [endpoint_endpoint]  (redirect)
- `endpoint:baux.baux_apercu_ephemere` -> `template:templates/bail_apercu.html` [endpoint_template]  (render_template)
- `endpoint:baux.baux_enregistrer_brouillon` -> `endpoint:baux.baux_liste` [endpoint_endpoint]  (redirect)
- `endpoint:baux.baux_generer` -> `endpoint:baux.baux_liste` [endpoint_endpoint]  (redirect)
- `endpoint:baux.baux_global` -> `template:templates/baux_global.html` [endpoint_template]  (render_template)
- `endpoint:baux.baux_importer` -> `endpoint:baux.baux_liste` [endpoint_endpoint]  (redirect)
- `endpoint:baux.baux_importer` -> `template:templates/bail_import_form.html` [endpoint_template]  (render_template)
- `endpoint:baux.baux_liste` -> `template:templates/baux_liste.html` [endpoint_template]  (render_template)
- `endpoint:biens.bien_amortissement` -> `template:templates/bien_amortissement.html` [endpoint_template]  (render_template)
- `endpoint:biens.bien_amortissement_init` -> `endpoint:biens.bien_amortissement` [endpoint_endpoint]  (redirect)
- `endpoint:biens.bien_checklist_documents` -> `template:templates/bien_checklist_documents.html` [endpoint_template]  (render_template)
- `endpoint:biens.bien_entretien` -> `template:templates/bien_entretien.html` [endpoint_template]  (render_template)
- `endpoint:biens.bien_entretien_ajouter` -> `endpoint:biens.bien_entretien` [endpoint_endpoint]  (redirect)
- `endpoint:biens.bien_entretien_fait` -> `endpoint:.biens_liste` [endpoint_endpoint]  (redirect)
- `endpoint:biens.bien_entretien_fait` -> `endpoint:biens.bien_entretien` [endpoint_endpoint]  (redirect)
- `endpoint:biens.bien_entretien_supprimer` -> `endpoint:.biens_liste` [endpoint_endpoint]  (redirect)
- `endpoint:biens.bien_entretien_supprimer` -> `endpoint:biens.bien_entretien` [endpoint_endpoint]  (redirect)
- `endpoint:biens.bien_exporter_dossier` -> `endpoint:biens.biens_modifier` [endpoint_endpoint]  (redirect)
- `endpoint:biens.bien_historique` -> `template:templates/bien_historique.html` [endpoint_template]  (render_template)
- `endpoint:biens.bien_photo_modifier` -> `endpoint:biens.bien_photos` [endpoint_endpoint]  (redirect)
- `endpoint:biens.bien_photo_supprimer` -> `endpoint:biens.bien_photos` [endpoint_endpoint]  (redirect)
- `endpoint:biens.bien_photos` -> `template:templates/bien_photos.html` [endpoint_template]  (render_template)
- `endpoint:biens.bien_photos_upload` -> `endpoint:biens.bien_photos` [endpoint_endpoint]  (redirect)
- `endpoint:biens.bien_timeline` -> `template:templates/biens_timeline.html` [endpoint_template]  (render_template)
- `endpoint:biens.biens_ajouter` -> `endpoint:.biens_liste` [endpoint_endpoint]  (redirect)
- `endpoint:biens.biens_ajouter` -> `template:templates/biens_form.html` [endpoint_template]  (render_template)
- `endpoint:biens.biens_liste` -> `template:templates/biens_liste.html` [endpoint_template]  (render_template)
- `endpoint:biens.biens_modifier` -> `endpoint:.biens_liste` [endpoint_endpoint]  (redirect)
- `endpoint:biens.biens_modifier` -> `template:templates/biens_form.html` [endpoint_template]  (render_template)
- `endpoint:biens.biens_supprimer` -> `endpoint:.biens_liste` [endpoint_endpoint]  (redirect)
- `endpoint:communications.communication_ajouter` -> `endpoint:.communications_liste` [endpoint_endpoint]  (redirect)
- `endpoint:communications.communication_ajouter` -> `template:templates/communication_form.html` [endpoint_template]  (render_template)
- `endpoint:communications.communications_liste` -> `template:templates/communications_liste.html` [endpoint_template]  (render_template)
- `endpoint:comptabilite.alertes` -> `template:templates/comptabilite_alertes.html` [endpoint_template]  (render_template)
- `endpoint:comptabilite.alias_rapprochement_regul_pluriel` -> `endpoint:comptabilite.rapprochement_generique_vue` [endpoint_endpoint]  (redirect)
- `endpoint:comptabilite.categories_comptables_lecture` -> `template:templates/categories_comptables.html` [endpoint_template]  (render_template)
- `endpoint:comptabilite.cockpit_appliquer_suggestion_releve_bancaire` -> `endpoint:comptabilite.cockpit_pre_comptabilite` [endpoint_endpoint]  (redirect)
- `endpoint:comptabilite.cockpit_pre_comptabilite` -> `template:templates/comptabilite_cockpit.html` [endpoint_template]  (render_template)
- `endpoint:comptabilite.cockpit_pre_comptabilite_hub` -> `endpoint:comptabilite.cockpit_pre_comptabilite` [endpoint_endpoint]  (redirect)
- `endpoint:comptabilite.cockpit_pre_comptabilite_hub` -> `template:templates/comptabilite_cockpit.html` [endpoint_template]  (render_template)
- `endpoint:comptabilite.cockpit_rattacher_releve_bancaire` -> `endpoint:comptabilite.cockpit_pre_comptabilite` [endpoint_endpoint]  (redirect)
- `endpoint:comptabilite.comptabilite_controle_vue` -> `template:templates/comptabilite_controle.html` [endpoint_template]  (render_template)
- `endpoint:comptabilite.dashboard` -> `template:templates/comptabilite_dashboard.html` [endpoint_template]  (render_template)
- `endpoint:comptabilite.rapprochement_generique_creer` -> `endpoint:comptabilite.rapprochement_generique_vue` [endpoint_endpoint]  (redirect)
- `endpoint:comptabilite.rapprochement_generique_supprimer` -> `endpoint:comptabilite.rapprochement_generique_vue` [endpoint_endpoint]  (redirect)
- `endpoint:comptabilite.rapprochement_generique_vue` -> `template:templates/rapprochement_generique.html` [endpoint_template]  (render_template)
- `endpoint:comptabilite.rapprochement_generique_vue` -> `template:templates/regularisation_rapprochement.html` [endpoint_template]  (render_template)
- `endpoint:comptabilite.rapprochements_liste` -> `template:templates/comptabilite_rapprochements_liste.html` [endpoint_template]  (render_template)
- `endpoint:comptabilite.socle_comptes_exercices` -> `template:templates/comptabilite_socle.html` [endpoint_template]  (render_template)
- `endpoint:comptabilite.socle_initialiser_2026` -> `endpoint:comptabilite.socle_comptes_exercices` [endpoint_endpoint]  (redirect)
- `endpoint:comptabilite.socle_modifier_exercice` -> `endpoint:comptabilite.socle_comptes_exercices` [endpoint_endpoint]  (redirect)
- `endpoint:comptabilite.vue_bien` -> `template:templates/comptabilite_bien.html` [endpoint_template]  (render_template)
- `endpoint:comptabilite.vue_bien_hub` -> `endpoint:comptabilite.vue_bien` [endpoint_endpoint]  (redirect)
- `endpoint:comptabilite.vue_bien_hub` -> `template:templates/comptabilite_bien_hub.html` [endpoint_template]  (render_template)
- `endpoint:comptabilite.vue_entite` -> `template:templates/comptabilite_controle.html` [endpoint_template]  (render_template)
- `endpoint:comptabilite.vue_entite_hub` -> `endpoint:comptabilite.vue_entite` [endpoint_endpoint]  (redirect)
- `endpoint:comptabilite.vue_entite_hub` -> `template:templates/comptabilite_entite_hub.html` [endpoint_template]  (render_template)
- `endpoint:dashboard.alertes_echeancier` -> `template:templates/echeancier.html` [endpoint_template]  (render_template)
- `endpoint:dashboard.alertes_page` -> `template:templates/alertes.html` [endpoint_template]  (render_template)
- `endpoint:dashboard.echeances` -> `template:templates/echeances.html` [endpoint_template]  (render_template)
- `endpoint:dashboard.export_excel` -> `endpoint:dashboard.index` [endpoint_endpoint]  (redirect)
- `endpoint:dashboard.export_page` -> `template:templates/export.html` [endpoint_template]  (render_template)
- `endpoint:dashboard.import_acemoney` -> `endpoint:dashboard.import_excel` [endpoint_endpoint]  (redirect)
- `endpoint:dashboard.import_excel` -> `template:templates/import.html` [endpoint_template]  (render_template)
- `endpoint:dashboard.import_qif` -> `endpoint:dashboard.import_excel` [endpoint_endpoint]  (redirect)
- `endpoint:dashboard.index` -> `template:templates/index.html` [endpoint_template]  (render_template)
- `endpoint:dashboard.recherche` -> `template:templates/recherche.html` [endpoint_template]  (render_template)
- `endpoint:dashboard.tresorerie` -> `template:templates/tresorerie.html` [endpoint_template]  (render_template)
- `endpoint:depenses.depense_ajouter` -> `endpoint:depenses.depense_ajouter` [endpoint_endpoint]  (redirect)
- `endpoint:depenses.depense_ajouter` -> `endpoint:depenses.depenses_liste` [endpoint_endpoint]  (redirect)
- `endpoint:depenses.depense_ajouter` -> `template:templates/depense_form.html` [endpoint_template]  (render_template)
- `endpoint:depenses.depense_modifier` -> `endpoint:depenses.depense_modifier` [endpoint_endpoint]  (redirect)
- `endpoint:depenses.depense_modifier` -> `endpoint:depenses.depenses_liste` [endpoint_endpoint]  (redirect)
- `endpoint:depenses.depense_modifier` -> `template:templates/depense_form.html` [endpoint_template]  (render_template)
- `endpoint:depenses.depense_supprimer` -> `endpoint:depenses.depenses_liste` [endpoint_endpoint]  (redirect)
- `endpoint:depenses.depenses_liste` -> `template:templates/depenses_liste.html` [endpoint_template]  (render_template)
- `endpoint:documents.documents_ajouter` -> `template:templates/documents_form.html` [endpoint_template]  (render_template)
- `endpoint:documents.documents_archivage` -> `template:templates/documents_archivage.html` [endpoint_template]  (render_template)
- `endpoint:documents.documents_importer_analyser` -> `endpoint:documents.documents_importer_formulaire` [endpoint_endpoint]  (redirect)
- `endpoint:documents.documents_importer_analyser` -> `endpoint:documents.documents_importer_preview` [endpoint_endpoint]  (redirect)
- `endpoint:documents.documents_importer_formulaire` -> `template:templates/documents_import_formulaire.html` [endpoint_template]  (render_template)
- `endpoint:documents.documents_importer_preview` -> `endpoint:documents.documents_importer_formulaire` [endpoint_endpoint]  (redirect)
- `endpoint:documents.documents_importer_preview` -> `template:templates/documents_import_preview.html` [endpoint_template]  (render_template)
- `endpoint:documents.documents_importer_sauvegarder` -> `endpoint:documents.documents_importer_formulaire` [endpoint_endpoint]  (redirect)
- `endpoint:documents.documents_importer_sauvegarder` -> `endpoint:documents.documents_importer_preview` [endpoint_endpoint]  (redirect)
- `endpoint:documents.documents_liste` -> `template:templates/documents_liste.html` [endpoint_template]  (render_template)
- `endpoint:documents.documents_modifier` -> `endpoint:documents.documents_liste` [endpoint_endpoint]  (redirect)
- `endpoint:documents.documents_modifier` -> `template:templates/documents_form.html` [endpoint_template]  (render_template)
- `endpoint:documents.documents_sans_date` -> `template:templates/documents_sans_date.html` [endpoint_template]  (render_template)
- `endpoint:edl.edl_comparer` -> `template:templates/edl_comparaison.html` [endpoint_template]  (render_template)
- `endpoint:edl.edl_detail` -> `endpoint:.edl_detail` [endpoint_endpoint]  (redirect)
- `endpoint:edl.edl_detail` -> `template:templates/edl_detail.html` [endpoint_template]  (render_template)
- `endpoint:edl.edl_liste` -> `template:templates/edl_liste.html` [endpoint_template]  (render_template)
- `endpoint:edl.edl_nouveau` -> `endpoint:.edl_detail` [endpoint_endpoint]  (redirect)
- `endpoint:edl.edl_nouveau` -> `template:templates/edl_nouveau.html` [endpoint_template]  (render_template)
- `endpoint:edl.edl_valider` -> `endpoint:edl.edl_liste` [endpoint_endpoint]  (redirect)
- `endpoint:fiscal.fiscal_2072` -> `endpoint:fiscal.fiscal_synthese` [endpoint_endpoint]  (redirect)
- `endpoint:fiscal.fiscal_2072` -> `template:templates/fiscal_2072.html` [endpoint_template]  (render_template)
- `endpoint:fiscal.fiscal_2072_attestation` -> `endpoint:fiscal.fiscal_2072` [endpoint_endpoint]  (redirect)
- `endpoint:fiscal.fiscal_2072_attestation` -> `endpoint:fiscal.fiscal_synthese` [endpoint_endpoint]  (redirect)
- `endpoint:fiscal.fiscal_2072_attestation` -> `template:templates/fiscal_2072_attestation.html` [endpoint_template]  (render_template)
- `endpoint:fiscal.fiscal_2072_choix` -> `endpoint:fiscal.fiscal_2072` [endpoint_endpoint]  (redirect)
- `endpoint:fiscal.fiscal_2072_choix` -> `template:templates/fiscal_2072_choix.html` [endpoint_template]  (render_template)
- `endpoint:fiscal.fiscal_consolidee` -> `template:templates/fiscal_consolidee.html` [endpoint_template]  (render_template)
- `endpoint:fiscal.fiscal_export` -> `endpoint:fiscal.fiscal_synthese` [endpoint_endpoint]  (redirect)
- `endpoint:fiscal.fiscal_hub` -> `template:templates/fiscal_hub.html` [endpoint_template]  (render_template)
- `endpoint:fiscal.fiscal_preparation` -> `template:templates/fiscal_preparation.html` [endpoint_template]  (render_template)
- `endpoint:fiscal.fiscal_preparation_export` -> `endpoint:fiscal.fiscal_preparation` [endpoint_endpoint]  (redirect)
- `endpoint:fiscal.fiscal_synthese` -> `template:templates/fiscal_synthese.html` [endpoint_template]  (render_template)
- `endpoint:fiscal.rentabilite_liste` -> `template:templates/rentabilite_liste.html` [endpoint_template]  (render_template)
- `endpoint:flux.flux_ajouter` -> `endpoint:flux.flux_liste` [endpoint_endpoint]  (redirect)
- `endpoint:flux.flux_ajouter` -> `template:templates/flux_form.html` [endpoint_template]  (render_template)
- `endpoint:flux.flux_derapprocher` -> `endpoint:flux.flux_liste` [endpoint_endpoint]  (redirect)
- `endpoint:flux.flux_enregistrer_paiement` -> `endpoint:flux.flux_enregistrer_paiement` [endpoint_endpoint]  (redirect)
- `endpoint:flux.flux_enregistrer_paiement` -> `endpoint:flux.flux_liste` [endpoint_endpoint]  (redirect)
- `endpoint:flux.flux_enregistrer_paiement` -> `template:templates/flux_paiement.html` [endpoint_template]  (render_template)
- `endpoint:flux.flux_generer` -> `endpoint:flux.flux_liste` [endpoint_endpoint]  (redirect)
- `endpoint:flux.flux_generer` -> `template:templates/flux_generer.html` [endpoint_template]  (render_template)
- `endpoint:flux.flux_liste` -> `template:templates/flux_liste.html` [endpoint_template]  (render_template)
- `endpoint:flux.flux_marquer_paye` -> `endpoint:flux.flux_liste` [endpoint_endpoint]  (redirect)
- `endpoint:flux.flux_modifier` -> `endpoint:flux.flux_liste` [endpoint_endpoint]  (redirect)
- `endpoint:flux.flux_modifier` -> `endpoint:flux.flux_modifier` [endpoint_endpoint]  (redirect)
- `endpoint:flux.flux_modifier` -> `template:templates/flux_form.html` [endpoint_template]  (render_template)
- `endpoint:flux.flux_supprimer` -> `endpoint:flux.flux_liste` [endpoint_endpoint]  (redirect)
- `endpoint:flux.gestion_deleguee_synthese` -> `template:templates/gestion_deleguee_synthese.html` [endpoint_template]  (render_template)
- `endpoint:flux.quittance_apercu` -> `template:templates/quittance_apercu.html` [endpoint_template]  (render_template)
- `endpoint:flux.quittance_envoyer` -> `endpoint:flux.quittances_liste` [endpoint_endpoint]  (redirect)
- `endpoint:flux.quittance_envoyer` -> `template:templates/quittance_envoyer.html` [endpoint_template]  (render_template)
- `endpoint:flux.quittance_importee_form` -> `endpoint:flux.quittances_liste` [endpoint_endpoint]  (redirect)
- `endpoint:flux.quittance_importee_form` -> `template:templates/quittance_importee_form.html` [endpoint_template]  (render_template)
- `endpoint:flux.quittance_importee_supprimer` -> `endpoint:flux.quittances_liste` [endpoint_endpoint]  (redirect)
- `endpoint:flux.quittance_pdf` -> `endpoint:flux.quittance_apercu` [endpoint_endpoint]  (redirect)
- `endpoint:flux.quittance_pdf` -> `template:templates/quittance_pdf.html` [endpoint_template]  (render_template)
- `endpoint:flux.quittance_trimestrielle` -> `template:templates/quittance_trimestrielle.html` [endpoint_template]  (render_template)
- `endpoint:flux.quittance_trimestrielle_pdf` -> `endpoint:flux.quittance_trimestrielle` [endpoint_endpoint]  (redirect)
- `endpoint:flux.quittance_trimestrielle_pdf` -> `template:templates/quittance_trimestrielle.html` [endpoint_template]  (render_template)
- `endpoint:flux.quittances_envoyer_mois` -> `template:templates/quittances_envoyer_mois.html` [endpoint_template]  (render_template)
- `endpoint:flux.quittances_liste` -> `template:templates/quittances_liste.html` [endpoint_template]  (render_template)
- `endpoint:flux.supprimer_document_flux` -> `endpoint:flux.flux_liste` [endpoint_endpoint]  (redirect)
- `endpoint:flux.supprimer_document_flux` -> `endpoint:flux.flux_modifier` [endpoint_endpoint]  (redirect)
- `endpoint:flux.telecharger_document_flux` -> `endpoint:flux.flux_liste` [endpoint_endpoint]  (redirect)
- `endpoint:flux.versement_gestionnaire_modifier` -> `endpoint:flux.quittances_liste` [endpoint_endpoint]  (redirect)
- `endpoint:flux.versement_gestionnaire_modifier` -> `template:templates/versement_gestionnaire_form.html` [endpoint_template]  (render_template)
- `endpoint:flux.versement_gestionnaire_nouveau` -> `endpoint:flux.quittances_liste` [endpoint_endpoint]  (redirect)
- `endpoint:flux.versement_gestionnaire_nouveau` -> `template:templates/versement_gestionnaire_form.html` [endpoint_template]  (render_template)
- `endpoint:flux.versement_gestionnaire_supprimer` -> `endpoint:flux.quittances_liste` [endpoint_endpoint]  (redirect)
- `endpoint:gestionnaires.gestionnaire_detail` -> `template:templates/gestionnaire_detail.html` [endpoint_template]  (render_template)
- `endpoint:gestionnaires.gestionnaires_ajouter` -> `endpoint:gestionnaires.gestionnaires_liste` [endpoint_endpoint]  (redirect)
- `endpoint:gestionnaires.gestionnaires_ajouter` -> `template:templates/gestionnaires_form.html` [endpoint_template]  (render_template)
- `endpoint:gestionnaires.gestionnaires_liste` -> `template:templates/gestionnaires_liste.html` [endpoint_template]  (render_template)
- `endpoint:gestionnaires.gestionnaires_modifier` -> `endpoint:gestionnaires.gestionnaire_detail` [endpoint_endpoint]  (redirect)
- `endpoint:gestionnaires.gestionnaires_modifier` -> `template:templates/gestionnaires_form.html` [endpoint_template]  (render_template)
- `endpoint:gestionnaires.gestionnaires_supprimer` -> `endpoint:gestionnaires.gestionnaire_detail` [endpoint_endpoint]  (redirect)
- `endpoint:gestionnaires.gestionnaires_supprimer` -> `endpoint:gestionnaires.gestionnaires_liste` [endpoint_endpoint]  (redirect)
- `endpoint:juridique.indices_hub` -> `template:templates/indices_hub.html` [endpoint_template]  (render_template)
- `endpoint:juridique.indices_irl` -> `endpoint:juridique.indices_irl` [endpoint_endpoint]  (redirect)
- `endpoint:juridique.indices_irl` -> `template:templates/indices_irl.html` [endpoint_template]  (render_template)
- `endpoint:juridique.indices_liste` -> `endpoint:juridique.indices_hub` [endpoint_endpoint]  (redirect)
- `endpoint:juridique.rss_alerte_marquer_traite` -> `endpoint:dashboard.index` [endpoint_endpoint]  (redirect)
- `endpoint:juridique.texte_juridique_abroger` -> `endpoint:juridique.textes_juridiques_liste` [endpoint_endpoint]  (redirect)
- `endpoint:juridique.texte_juridique_ajouter` -> `endpoint:juridique.textes_juridiques_liste` [endpoint_endpoint]  (redirect)
- `endpoint:juridique.texte_juridique_ajouter` -> `template:templates/texte_juridique_form.html` [endpoint_template]  (render_template)
- `endpoint:juridique.texte_juridique_consulter_api` -> `endpoint:juridique.textes_juridiques_liste` [endpoint_endpoint]  (redirect)
- `endpoint:juridique.texte_juridique_consulter_api` -> `template:templates/texte_juridique_detail.html` [endpoint_template]  (render_template)
- `endpoint:juridique.texte_juridique_marquer_traite` -> `endpoint:juridique.textes_juridiques_liste` [endpoint_endpoint]  (redirect)
- `endpoint:juridique.texte_juridique_marquer_verifie_mensuel` -> `endpoint:juridique.textes_juridiques_liste` [endpoint_endpoint]  (redirect)
- `endpoint:juridique.texte_juridique_modifier` -> `endpoint:juridique.textes_juridiques_liste` [endpoint_endpoint]  (redirect)
- `endpoint:juridique.texte_juridique_modifier` -> `template:templates/texte_juridique_form.html` [endpoint_template]  (render_template)
- `endpoint:juridique.texte_juridique_supprimer` -> `endpoint:juridique.textes_juridiques_liste` [endpoint_endpoint]  (redirect)
- `endpoint:juridique.textes_juridiques_initialiser` -> `endpoint:juridique.textes_juridiques_liste` [endpoint_endpoint]  (redirect)
- `endpoint:juridique.textes_juridiques_liste` -> `template:templates/textes_juridiques_liste.html` [endpoint_template]  (render_template)
- `endpoint:juridique.textes_juridiques_verifier` -> `endpoint:juridique.textes_juridiques_liste` [endpoint_endpoint]  (redirect)
- `endpoint:locataires.locataire_dossier_legal` -> `template:templates/locataire_dossier_legal.html` [endpoint_template]  (render_template)
- `endpoint:locataires.locataire_sortie` -> `template:templates/locataire_sortie.html` [endpoint_template]  (render_template)
- `endpoint:locataires.locataire_sortie_bilan` -> `template:templates/locataire_sortie_bilan.html` [endpoint_template]  (render_template)
- `endpoint:locataires.locataire_sortie_bilan_pdf` -> `endpoint:locataires.locataire_sortie_bilan` [endpoint_endpoint]  (redirect)
- `endpoint:locataires.locataires_ajouter` -> `endpoint:locataires.locataires_liste` [endpoint_endpoint]  (redirect)
- `endpoint:locataires.locataires_ajouter` -> `template:templates/locataires_form.html` [endpoint_template]  (render_template)
- `endpoint:locataires.locataires_liste` -> `template:templates/locataires_liste.html` [endpoint_template]  (render_template)
- `endpoint:locataires.locataires_modifier` -> `endpoint:locataires.locataires_liste` [endpoint_endpoint]  (redirect)
- `endpoint:locataires.locataires_modifier` -> `template:templates/locataires_form.html` [endpoint_template]  (render_template)
- `endpoint:locataires.locataires_supprimer` -> `endpoint:locataires.locataires_liste` [endpoint_endpoint]  (redirect)
- `endpoint:locatif.alertes_bail` -> `template:templates/alertes_bail.html` [endpoint_template]  (render_template)
- `endpoint:locatif.alertes_bail_desactiver` -> `endpoint:locatif.alertes_bail` [endpoint_endpoint]  (redirect)
- `endpoint:locatif.alertes_bail_email` -> `endpoint:locatif.alertes_bail` [endpoint_endpoint]  (redirect)
- `endpoint:locatif.avis_apercu` -> `template:templates/avis_apercu.html` [endpoint_template]  (render_template)
- `endpoint:locatif.avis_envoyer_email` -> `endpoint:locatif.avis_apercu` [endpoint_endpoint]  (redirect)
- `endpoint:locatif.avis_envoyer_mois` -> `template:templates/avis_envoyer_mois.html` [endpoint_template]  (render_template)
- `endpoint:locatif.avis_liste` -> `template:templates/avis_liste.html` [endpoint_template]  (render_template)
- `endpoint:locatif.avis_pdf` -> `endpoint:locatif.avis_apercu` [endpoint_endpoint]  (redirect)
- `endpoint:locatif.conge_detail` -> `template:templates/conge_detail.html` [endpoint_template]  (render_template)
- `endpoint:locatif.conge_toggle_checklist` -> `endpoint:locatif.conge_detail` [endpoint_endpoint]  (redirect)
- `endpoint:locatif.conges_liste` -> `template:templates/conges_liste.html` [endpoint_template]  (render_template)
- `endpoint:locatif.contentieux_ajouter_action` -> `endpoint:locatif.contentieux_detail` [endpoint_endpoint]  (redirect)
- `endpoint:locatif.contentieux_clore` -> `endpoint:locatif.contentieux_liste` [endpoint_endpoint]  (redirect)
- `endpoint:locatif.contentieux_detail` -> `endpoint:locatif.contentieux_liste` [endpoint_endpoint]  (redirect)
- `endpoint:locatif.contentieux_detail` -> `template:templates/contentieux_detail.html` [endpoint_template]  (render_template)
- `endpoint:locatif.contentieux_escalader` -> `endpoint:locatif.contentieux_detail` [endpoint_endpoint]  (redirect)
- `endpoint:locatif.contentieux_liste` -> `template:templates/contentieux_liste.html` [endpoint_template]  (render_template)
- `endpoint:locatif.dg_lettre_restitution` -> `template:templates/dg_lettre_restitution.html` [endpoint_template]  (render_template)
- `endpoint:locatif.dg_lettre_restitution_pdf` -> `endpoint:locatif.dg_lettre_restitution` [endpoint_endpoint]  (redirect)
- `endpoint:locatif.dg_liste` -> `template:templates/dg_liste.html` [endpoint_template]  (render_template)
- `endpoint:locatif.dg_restitution` -> `endpoint:locatif.dg_liste` [endpoint_endpoint]  (redirect)
- `endpoint:locatif.dg_restitution` -> `endpoint:locatif.dg_restitution` [endpoint_endpoint]  (redirect)
- `endpoint:locatif.dg_restitution` -> `template:templates/dg_restitution_form.html` [endpoint_template]  (render_template)
- `endpoint:locatif.dg_restitution_apercu` -> `template:templates/dg_restitution_apercu.html` [endpoint_template]  (render_template)
- `endpoint:locatif.dg_restitution_pdf` -> `endpoint:locatif.dg_restitution_apercu` [endpoint_endpoint]  (redirect)
- `endpoint:locatif.gestionnaire_regularisations` -> `endpoint:locatif.regularisation_liste` [endpoint_endpoint]  (redirect)
- `endpoint:locatif.indice_commercial_ajouter` -> `endpoint:locatif.indices_commerciaux_liste` [endpoint_endpoint]  (redirect)
- `endpoint:locatif.indice_commercial_supprimer` -> `endpoint:locatif.indices_commerciaux_liste` [endpoint_endpoint]  (redirect)
- `endpoint:locatif.indices_commerciaux_liste` -> `template:templates/indices_commerciaux.html` [endpoint_template]  (render_template)
- `endpoint:locatif.ouvrir_contentieux_route` -> `endpoint:locatif.contentieux_detail` [endpoint_endpoint]  (redirect)
- `endpoint:locatif.ouvrir_contentieux_route` -> `endpoint:locatif.contentieux_liste` [endpoint_endpoint]  (redirect)
- `endpoint:locatif.rapport_mensuel_pdf` -> `endpoint:locatif.rapports_liste` [endpoint_endpoint]  (redirect)
- `endpoint:locatif.rapports_liste` -> `template:templates/rapports.html` [endpoint_template]  (render_template)
- `endpoint:locatif.regularisation_ajouter` -> `endpoint:locatif.regularisation_liste` [endpoint_endpoint]  (redirect)
- `endpoint:locatif.regularisation_ajouter` -> `template:templates/regularisation_form.html` [endpoint_template]  (render_template)
- `endpoint:locatif.regularisation_decompte_pdf` -> `endpoint:locatif.regularisation_liste` [endpoint_endpoint]  (redirect)
- `endpoint:locatif.regularisation_decompte_pdf` -> `template:templates/regularisation_decompte_locataire_pdf.html` [endpoint_template]  (render_template)
- `endpoint:locatif.regularisation_guide` -> `endpoint:locatif.regularisation_guide` [endpoint_endpoint]  (redirect)
- `endpoint:locatif.regularisation_guide` -> `template:templates/regularisation_guide.html` [endpoint_template]  (render_template)
- `endpoint:locatif.regularisation_liste` -> `template:templates/regularisation_liste.html` [endpoint_template]  (render_template)
- `endpoint:locatif.regularisation_notice` -> `template:templates/regularisation_notice.html` [endpoint_template]  (render_template)
- `endpoint:locatif.regularisation_rapprochement` -> `template:templates/regularisation_rapprochement.html` [endpoint_template]  (render_template)
- `endpoint:locatif.regularisation_rapprochement_creer` -> `endpoint:locatif.regularisation_rapprochement` [endpoint_endpoint]  (redirect)
- `endpoint:locatif.regularisation_rapprochement_ignorer` -> `endpoint:locatif.regularisation_rapprochement` [endpoint_endpoint]  (redirect)
- `endpoint:locatif.regularisation_rapprochement_recalculer` -> `endpoint:locatif.regularisation_rapprochement` [endpoint_endpoint]  (redirect)
- `endpoint:locatif.regularisation_rapprochement_supprimer` -> `endpoint:locatif.regularisation_rapprochement` [endpoint_endpoint]  (redirect)
- `endpoint:locatif.regularisation_rapprochement_valider` -> `endpoint:locatif.regularisation_rapprochement` [endpoint_endpoint]  (redirect)
- `endpoint:locatif.regularisation_supprimer` -> `endpoint:locatif.regularisation_liste` [endpoint_endpoint]  (redirect)
- `endpoint:locatif.relance_apercu` -> `template:templates/relance_apercu.html` [endpoint_template]  (render_template)
- `endpoint:locatif.relance_email` -> `endpoint:locatif.relances_liste` [endpoint_endpoint]  (redirect)
- `endpoint:locatif.relance_pdf` -> `endpoint:locatif.relance_apercu` [endpoint_endpoint]  (redirect)
- `endpoint:locatif.relances_liste` -> `template:templates/relances_liste.html` [endpoint_template]  (render_template)
- `endpoint:locatif.renouvellement_appliquer` -> `endpoint:locatif.renouvellement_baux` [endpoint_endpoint]  (redirect)
- `endpoint:locatif.renouvellement_appliquer_tous` -> `endpoint:locatif.renouvellement_baux` [endpoint_endpoint]  (redirect)
- `endpoint:locatif.renouvellement_baux` -> `template:templates/renouvellement_baux.html` [endpoint_template]  (render_template)
- `endpoint:locatif.revision_appliquer_new` -> `endpoint:locatif.revision_liste` [endpoint_endpoint]  (redirect)
- `endpoint:locatif.revision_appliquer_tous` -> `template:templates/revision_appliquer_tous.html` [endpoint_template]  (render_template)
- `endpoint:locatif.revision_lettre_apercu` -> `template:templates/revision_lettre.html` [endpoint_template]  (render_template)
- `endpoint:locatif.revision_lettre_pdf` -> `endpoint:locatif.revision_lettre_apercu` [endpoint_endpoint]  (redirect)
- `endpoint:locatif.revision_liste` -> `template:templates/revision_liste.html` [endpoint_template]  (render_template)
- `endpoint:locatif.revision_manuelle` -> `template:templates/revision_manuelle.html` [endpoint_template]  (render_template)
- `endpoint:locatif.syndic_regularisations` -> `endpoint:locatif.regularisation_liste` [endpoint_endpoint]  (redirect)
- `endpoint:parametres.archives_liste` -> `template:templates/archives.html` [endpoint_template]  (render_template)
- `endpoint:parametres.archives_restaurer` -> `endpoint:parametres.archives_liste` [endpoint_endpoint]  (redirect)
- `endpoint:parametres.backup` -> `endpoint:parametres.backup` [endpoint_endpoint]  (redirect)
- `endpoint:parametres.backup` -> `template:templates/backup.html` [endpoint_template]  (render_template)
- `endpoint:parametres.cartographie_graphe` -> `template:templates/cartographie_graphe.html` [endpoint_template]  (render_template)
- `endpoint:parametres.controle_bascule` -> `template:templates/controle_bascule.html` [endpoint_template]  (render_template)
- `endpoint:parametres.journal_audit_page` -> `template:templates/journal_audit.html` [endpoint_template]  (render_template)
- `endpoint:parametres.journal_purger` -> `endpoint:parametres.journal_audit_page` [endpoint_endpoint]  (redirect)
- `endpoint:parametres.modeles_email_liste` -> `template:templates/modeles_email_liste.html` [endpoint_template]  (render_template)
- `endpoint:parametres.modeles_email_modifier` -> `endpoint:parametres.modeles_email_liste` [endpoint_endpoint]  (redirect)
- `endpoint:parametres.modeles_email_modifier` -> `template:templates/modeles_email_form.html` [endpoint_template]  (render_template)
- `endpoint:parametres.modeles_email_reinitialiser` -> `endpoint:parametres.modeles_email_modifier` [endpoint_endpoint]  (redirect)
- `endpoint:parametres.ocr_analyser` -> `template:templates/ocr.html` [endpoint_template]  (render_template)
- `endpoint:parametres.parametres_api_legifrance` -> `endpoint:parametres.parametres_api_legifrance` [endpoint_endpoint]  (redirect)
- `endpoint:parametres.parametres_api_legifrance` -> `template:templates/parametres_api_legifrance.html` [endpoint_template]  (render_template)
- `endpoint:parametres.parametres_gemma` -> `endpoint:parametres.parametres_gemma` [endpoint_endpoint]  (redirect)
- `endpoint:parametres.parametres_gemma` -> `template:templates/parametres_gemma.html` [endpoint_template]  (render_template)
- `endpoint:parametres.parametres_hub` -> `template:templates/parametres_hub.html` [endpoint_template]  (render_template)
- `endpoint:parametres.parametres_smtp` -> `endpoint:parametres.parametres_smtp` [endpoint_endpoint]  (redirect)
- `endpoint:parametres.parametres_smtp` -> `template:templates/parametres_smtp.html` [endpoint_template]  (render_template)
- `endpoint:parametres.saisie_guidee` -> `template:templates/saisie_guidee.html` [endpoint_template]  (render_template)
- `endpoint:rapprochement.rapprochement` -> `template:templates/rapprochement.html` [endpoint_template]  (render_template)
- `endpoint:rapprochement.rapprochement_matcher` -> `endpoint:rapprochement.rapprochement` [endpoint_endpoint]  (redirect)
- `endpoint:rapprochement.rapprochement_supprimer` -> `endpoint:rapprochement.rapprochement` [endpoint_endpoint]  (redirect)
- `endpoint:rapprochement.rapprochement_upload` -> `endpoint:rapprochement.rapprochement` [endpoint_endpoint]  (redirect)
- `endpoint:recherche_documents.recherche_documents` -> `template:templates/recherche_documents.html` [endpoint_template]  (render_template)
- `endpoint:sinistres.sinistres_ajouter` -> `endpoint:sinistres.sinistres_liste` [endpoint_endpoint]  (redirect)
- `endpoint:sinistres.sinistres_ajouter` -> `template:templates/sinistres_form.html` [endpoint_template]  (render_template)
- `endpoint:sinistres.sinistres_liste` -> `template:templates/sinistres_liste.html` [endpoint_template]  (render_template)
- `endpoint:sinistres.sinistres_modifier` -> `endpoint:sinistres.sinistres_liste` [endpoint_endpoint]  (redirect)
- `endpoint:sinistres.sinistres_modifier` -> `template:templates/sinistres_form.html` [endpoint_template]  (render_template)
- `endpoint:sinistres.sinistres_supprimer` -> `endpoint:sinistres.sinistres_liste` [endpoint_endpoint]  (redirect)
- `endpoint:societes.societes_ajouter` -> `endpoint:societes.societes_liste` [endpoint_endpoint]  (redirect)
- `endpoint:societes.societes_ajouter` -> `template:templates/societes_form.html` [endpoint_template]  (render_template)
- `endpoint:societes.societes_associe_enregistrer` -> `endpoint:societes.societes_modifier` [endpoint_endpoint]  (redirect)
- `endpoint:societes.societes_associe_supprimer` -> `endpoint:societes.societes_modifier` [endpoint_endpoint]  (redirect)
- `endpoint:societes.societes_liste` -> `template:templates/societes_liste.html` [endpoint_template]  (render_template)
- `endpoint:societes.societes_modifier` -> `endpoint:societes.societes_liste` [endpoint_endpoint]  (redirect)
- `endpoint:societes.societes_modifier` -> `template:templates/societes_form.html` [endpoint_template]  (render_template)
- `endpoint:societes.societes_supprimer` -> `endpoint:societes.societes_liste` [endpoint_endpoint]  (redirect)
- `endpoint:syndics.syndic_detail` -> `template:templates/syndic_detail.html` [endpoint_template]  (render_template)
- `endpoint:syndics.syndics_ajouter` -> `endpoint:syndics.syndics_liste` [endpoint_endpoint]  (redirect)
- `endpoint:syndics.syndics_ajouter` -> `template:templates/syndics_form.html` [endpoint_template]  (render_template)
- `endpoint:syndics.syndics_liste` -> `template:templates/syndics_liste.html` [endpoint_template]  (render_template)
- `endpoint:syndics.syndics_modifier` -> `endpoint:syndics.syndic_detail` [endpoint_endpoint]  (redirect)
- `endpoint:syndics.syndics_modifier` -> `template:templates/syndics_form.html` [endpoint_template]  (render_template)
- `endpoint:syndics.syndics_supprimer` -> `endpoint:syndics.syndic_detail` [endpoint_endpoint]  (redirect)
- `endpoint:syndics.syndics_supprimer` -> `endpoint:syndics.syndics_liste` [endpoint_endpoint]  (redirect)
- `endpoint:travaux.travaux_ajouter` -> `endpoint:travaux.travaux_liste` [endpoint_endpoint]  (redirect)
- `endpoint:travaux.travaux_ajouter` -> `template:templates/travaux_form.html` [endpoint_template]  (render_template)
- `endpoint:travaux.travaux_liste` -> `template:templates/travaux_liste.html` [endpoint_template]  (render_template)
- `endpoint:travaux.travaux_modifier` -> `endpoint:travaux.travaux_liste` [endpoint_endpoint]  (redirect)
- `endpoint:travaux.travaux_modifier` -> `template:templates/travaux_form.html` [endpoint_template]  (render_template)
- `endpoint:travaux.travaux_supprimer` -> `endpoint:travaux.travaux_liste` [endpoint_endpoint]  (redirect)
- `service:ocr_service` -> `artifact:pdf` [service_artifact]  (artifact_reference)
- `service:ocr_service` -> `table:biens` [service_table]  (sql_reference)
- `service:ocr_service` -> `table:flux_financiers` [service_table]  (sql_reference)
- `service:ocr_service` -> `table:locataires` [service_table]  (sql_reference)
- `service:ocr_service` -> `table:releve_bancaire` [service_table]  (sql_reference)
- `service:services.alimentation_pre_comptabilite` -> `table:comptes_bancaires` [service_table]  (sql_reference)
- `service:services.alimentation_pre_comptabilite` -> `table:exercices_comptables` [service_table]  (sql_reference)
- `service:services.alimentation_pre_comptabilite` -> `table:releve_bancaire` [service_table]  (sql_reference)
- `service:services.cache_ia` -> `table:cache_extraction_ia` [service_table]  (sql_reference)
- `service:services.checklist_documents` -> `table:biens` [service_table]  (sql_reference)
- `service:services.checklist_documents` -> `table:document_biens` [service_table]  (sql_reference)
- `service:services.checklist_documents` -> `table:documents` [service_table]  (sql_reference)
- `service:services.checklist_documents` -> `table:documents_obligatoires_par_usage` [service_table]  (sql_reference)
- `service:services.cockpit_pre_comptabilite` -> `table:biens` [service_table]  (sql_reference)
- `service:services.cockpit_pre_comptabilite` -> `table:comptes_bancaires` [service_table]  (sql_reference)
- `service:services.cockpit_pre_comptabilite` -> `table:depenses` [service_table]  (sql_reference)
- `service:services.cockpit_pre_comptabilite` -> `table:document_biens` [service_table]  (sql_reference)
- `service:services.cockpit_pre_comptabilite` -> `table:documents` [service_table]  (sql_reference)
- `service:services.cockpit_pre_comptabilite` -> `table:exercices_comptables` [service_table]  (sql_reference)
- `service:services.cockpit_pre_comptabilite` -> `table:flux_financiers` [service_table]  (sql_reference)
- `service:services.cockpit_pre_comptabilite` -> `table:locataires` [service_table]  (sql_reference)
- `service:services.cockpit_pre_comptabilite` -> `table:rapprochements` [service_table]  (sql_reference)
- `service:services.cockpit_pre_comptabilite` -> `table:regularisations_charges` [service_table]  (sql_reference)
- `service:services.cockpit_pre_comptabilite` -> `table:releve_bancaire` [service_table]  (sql_reference)
- `service:services.comptabilite_alertes` -> `artifact:pdf` [service_artifact]  (artifact_reference)
- `service:services.comptabilite_alertes` -> `table:biens` [service_table]  (sql_reference)
- `service:services.comptabilite_alertes` -> `table:depenses` [service_table]  (sql_reference)
- `service:services.comptabilite_alertes` -> `table:documents` [service_table]  (sql_reference)
- `service:services.comptabilite_alertes` -> `table:flux_financiers` [service_table]  (sql_reference)
- `service:services.comptabilite_alertes` -> `table:locataires` [service_table]  (sql_reference)
- `service:services.comptabilite_alertes` -> `table:rapprochements` [service_table]  (sql_reference)
- `service:services.comptabilite_alertes` -> `table:regularisations_charges` [service_table]  (sql_reference)
- `service:services.comptabilite_alertes` -> `table:syndics` [service_table]  (sql_reference)
- `service:services.comptabilite_alertes` -> `table:versements_gestionnaire` [service_table]  (sql_reference)
- `service:services.comptabilite_categorisation` -> `table:depenses` [service_table]  (sql_reference)
- `service:services.comptabilite_controle` -> `table:baux` [service_table]  (sql_reference)
- `service:services.comptabilite_controle` -> `table:bien_gestionnaires` [service_table]  (sql_reference)
- `service:services.comptabilite_controle` -> `table:bien_syndics` [service_table]  (sql_reference)
- `service:services.comptabilite_controle` -> `table:biens` [service_table]  (sql_reference)
- `service:services.comptabilite_controle` -> `table:categories_comptables` [service_table]  (sql_reference)
- `service:services.comptabilite_controle` -> `table:depenses` [service_table]  (sql_reference)
- `service:services.comptabilite_controle` -> `table:documents` [service_table]  (sql_reference)
- `service:services.comptabilite_controle` -> `table:flux_financiers` [service_table]  (sql_reference)
- `service:services.comptabilite_controle` -> `table:gestionnaires` [service_table]  (sql_reference)
- `service:services.comptabilite_controle` -> `table:locataires` [service_table]  (sql_reference)
- `service:services.comptabilite_controle` -> `table:rapprochements` [service_table]  (sql_reference)
- `service:services.comptabilite_controle` -> `table:regularisations_charges` [service_table]  (sql_reference)
- `service:services.comptabilite_controle` -> `table:societes` [service_table]  (sql_reference)
- `service:services.comptabilite_controle` -> `table:syndics` [service_table]  (sql_reference)
- `service:services.comptabilite_controle` -> `table:versements_gestionnaire` [service_table]  (sql_reference)
- `service:services.comptes_exercices` -> `table:comptes_bancaires` [service_table]  (sql_reference)
- `service:services.comptes_exercices` -> `table:exercices_comptables` [service_table]  (sql_reference)
- `service:services.comptes_exercices` -> `table:societes` [service_table]  (sql_reference)
- `service:services.controle_bascule` -> `table:amortissements` [service_table]  (sql_reference)
- `service:services.controle_bascule` -> `table:associes` [service_table]  (sql_reference)
- `service:services.controle_bascule` -> `table:baux` [service_table]  (sql_reference)
- `service:services.controle_bascule` -> `table:biens` [service_table]  (sql_reference)
- `service:services.controle_bascule` -> `table:document_biens` [service_table]  (sql_reference)
- `service:services.controle_bascule` -> `table:document_locataires` [service_table]  (sql_reference)
- `service:services.controle_bascule` -> `table:documents` [service_table]  (sql_reference)
- `service:services.controle_bascule` -> `table:documents_obligatoires_par_usage` [service_table]  (sql_reference)
- `service:services.controle_bascule` -> `table:flux_financiers` [service_table]  (sql_reference)
- `service:services.controle_bascule` -> `table:locataires` [service_table]  (sql_reference)
- `service:services.controle_bascule` -> `table:quittances_importees` [service_table]  (sql_reference)
- `service:services.controle_bascule` -> `table:societes` [service_table]  (sql_reference)
- `service:services.controle_bascule` -> `table:versements_gestionnaire` [service_table]  (sql_reference)
- `service:services.controle_relationnel_documents` -> `artifact:docx` [service_artifact]  (artifact_reference)
- `service:services.controle_relationnel_documents` -> `artifact:pdf` [service_artifact]  (artifact_reference)
- `service:services.controle_relationnel_documents` -> `table:baux` [service_table]  (sql_reference)
- `service:services.controle_relationnel_documents` -> `table:biens` [service_table]  (sql_reference)
- `service:services.controle_relationnel_documents` -> `table:document_biens` [service_table]  (sql_reference)
- `service:services.controle_relationnel_documents` -> `table:document_locataires` [service_table]  (sql_reference)
- `service:services.controle_relationnel_documents` -> `table:documents` [service_table]  (sql_reference)
- `service:services.controle_relationnel_documents` -> `table:documents_locataire` [service_table]  (sql_reference)
- `service:services.controle_relationnel_documents` -> `table:locataires` [service_table]  (sql_reference)
- `service:services.detection_ecarts` -> `table:artisans` [service_table]  (sql_reference)
- `service:services.dossier_legal` -> `table:baux` [service_table]  (sql_reference)
- `service:services.dossier_legal` -> `table:biens` [service_table]  (sql_reference)
- `service:services.dossier_legal` -> `table:document_biens` [service_table]  (sql_reference)
- `service:services.dossier_legal` -> `table:document_locataires` [service_table]  (sql_reference)
- `service:services.dossier_legal` -> `table:documents` [service_table]  (sql_reference)
- `service:services.dossier_legal` -> `table:documents_locataire` [service_table]  (sql_reference)
- `service:services.dossier_legal` -> `table:locataires` [service_table]  (sql_reference)
- `service:services.export_dossier` -> `artifact:csv` [service_artifact]  (artifact_reference)
- `service:services.export_dossier` -> `artifact:pdf` [service_artifact]  (artifact_reference)
- `service:services.export_dossier` -> `artifact:zip` [service_artifact]  (artifact_reference)
- `service:services.export_dossier` -> `table:biens` [service_table]  (sql_reference)
- `service:services.export_dossier` -> `table:locataires` [service_table]  (sql_reference)
- `service:services.gemma_client` -> `artifact:pdf` [service_artifact]  (artifact_reference)
- `service:services.gemma_client` -> `table:gemma_corrections_historique` [service_table]  (sql_reference)
- `service:services.gemma_client` -> `table:parametres` [service_table]  (sql_reference)
- `service:services.gemma_import_client` -> `artifact:pdf` [service_artifact]  (artifact_reference)
- `service:services.gemma_import_client` -> `table:gemma_corrections_historique` [service_table]  (sql_reference)
- `service:services.gemma_import_client` -> `table:parametres` [service_table]  (sql_reference)
- `service:services.gestion_deleguee_synthese` -> `artifact:pdf` [service_artifact]  (artifact_reference)
- `service:services.gestion_deleguee_synthese` -> `table:biens` [service_table]  (sql_reference)
- `service:services.gestion_deleguee_synthese` -> `table:quittances_importees` [service_table]  (sql_reference)
- `service:services.gestion_deleguee_synthese` -> `table:societes` [service_table]  (sql_reference)
- `service:services.gestion_deleguee_synthese` -> `table:versements_gestionnaire` [service_table]  (sql_reference)
- `service:services.ocr_cascade` -> `artifact:pdf` [service_artifact]  (artifact_reference)
- `service:services.qif_import` -> `table:comptes_bancaires` [service_table]  (sql_reference)
- `service:services.qif_import` -> `table:exercices_comptables` [service_table]  (sql_reference)
- `service:services.qif_import` -> `table:releve_bancaire` [service_table]  (sql_reference)
- `service:services.rapprochement_engine` -> `table:bien_gestionnaires` [service_table]  (sql_reference)
- `service:services.rapprochement_engine` -> `table:bien_syndics` [service_table]  (sql_reference)
- `service:services.rapprochement_engine` -> `table:gestionnaires` [service_table]  (sql_reference)
- `service:services.rapprochement_engine` -> `table:locataires` [service_table]  (sql_reference)
- `service:services.rapprochement_engine` -> `table:syndics` [service_table]  (sql_reference)
- `service:services.rapprochement_propositions` -> `table:biens` [service_table]  (sql_reference)
- `service:services.rapprochement_propositions` -> `table:comptes_bancaires` [service_table]  (sql_reference)
- `service:services.rapprochement_propositions` -> `table:depenses` [service_table]  (sql_reference)
- `service:services.rapprochement_propositions` -> `table:document_biens` [service_table]  (sql_reference)
- `service:services.rapprochement_propositions` -> `table:document_locataires` [service_table]  (sql_reference)
- `service:services.rapprochement_propositions` -> `table:documents` [service_table]  (sql_reference)
- `service:services.rapprochement_propositions` -> `table:flux_financiers` [service_table]  (sql_reference)
- `service:services.rapprochement_propositions` -> `table:locataires` [service_table]  (sql_reference)
- `service:services.rapprochement_propositions` -> `table:quittances_importees` [service_table]  (sql_reference)
- `service:services.rapprochement_propositions` -> `table:rapprochements` [service_table]  (sql_reference)
- `service:services.rapprochement_propositions` -> `table:regularisations_charges` [service_table]  (sql_reference)
- `service:services.rapprochement_propositions` -> `table:releve_bancaire` [service_table]  (sql_reference)
- `service:services.rapprochement_propositions` -> `table:societes` [service_table]  (sql_reference)
- `service:services.rapprochement_propositions` -> `table:versements_gestionnaire` [service_table]  (sql_reference)
- `service:services.regles_pre_comptabilite` -> `table:comptes_bancaires` [service_table]  (sql_reference)
- `service:services.regles_pre_comptabilite` -> `table:exercices_comptables` [service_table]  (sql_reference)
- `service:services.regles_pre_comptabilite` -> `table:regles_pre_comptabilite` [service_table]  (sql_reference)
- `service:services.regles_pre_comptabilite` -> `table:releve_bancaire` [service_table]  (sql_reference)
- `service:services.scan_detector` -> `artifact:pdf` [service_artifact]  (artifact_reference)
- `table:actions_contentieux` -> `table:contentieux` [table_table]  (foreign_key)
- `table:amortissements` -> `table:biens` [table_table]  (foreign_key)
- `table:associes` -> `table:societes` [table_table]  (foreign_key)
- `table:baux` -> `table:locataires` [table_table]  (foreign_key)
- `table:bien_gestionnaires` -> `table:biens` [table_table]  (foreign_key)
- `table:bien_gestionnaires` -> `table:gestionnaires` [table_table]  (foreign_key)
- `table:bien_syndics` -> `table:biens` [table_table]  (foreign_key)
- `table:bien_syndics` -> `table:syndics` [table_table]  (foreign_key)
- `table:biens` -> `table:societes` [table_table]  (foreign_key)
- `table:checklist_conge` -> `table:locataires` [table_table]  (foreign_key)
- `table:communications` -> `table:locataires` [table_table]  (foreign_key)
- `table:comptes_bancaires` -> `table:societes` [table_table]  (foreign_key)
- `table:contentieux` -> `table:locataires` [table_table]  (foreign_key)
- `table:document_biens` -> `table:biens` [table_table]  (foreign_key)
- `table:document_biens` -> `table:documents` [table_table]  (foreign_key)
- `table:document_locataires` -> `table:documents` [table_table]  (foreign_key)
- `table:document_locataires` -> `table:locataires` [table_table]  (foreign_key)
- `table:documents_flux` -> `table:flux_financiers` [table_table]  (foreign_key)
- `table:documents_locataire` -> `table:locataires` [table_table]  (foreign_key)
- `table:edl_elements` -> `table:edl_pieces` [table_table]  (foreign_key)
- `table:edl_pieces` -> `table:etats_lieux` [table_table]  (foreign_key)
- `table:entretien_bien` -> `table:biens` [table_table]  (foreign_key)
- `table:etats_lieux` -> `table:biens` [table_table]  (foreign_key)
- `table:etats_lieux` -> `table:locataires` [table_table]  (foreign_key)
- `table:exercices_comptables` -> `table:societes` [table_table]  (foreign_key)
- `table:flux_financiers` -> `table:locataires` [table_table]  (foreign_key)
- `table:flux_paiements_details` -> `table:flux_financiers` [table_table]  (foreign_key)
- `table:gemma_corrections_historique` -> `table:regularisations_charges` [table_table]  (foreign_key)
- `table:historique_occupation` -> `table:biens` [table_table]  (foreign_key)
- `table:historique_occupation` -> `table:locataires` [table_table]  (foreign_key)
- `table:historique_revisions` -> `table:locataires` [table_table]  (foreign_key)
- `table:locataires` -> `table:biens` [table_table]  (foreign_key)
- `table:photos_bien` -> `table:biens` [table_table]  (foreign_key)
- `table:quittances_importees` -> `table:biens` [table_table]  (foreign_key)
- `table:quittances_importees` -> `table:locataires` [table_table]  (foreign_key)
- `table:rapprochements` -> `table:regularisations_charges` [table_table]  (foreign_key)
- `table:regles_pre_comptabilite` -> `table:comptes_bancaires` [table_table]  (foreign_key)
- `table:regles_pre_comptabilite` -> `table:societes` [table_table]  (foreign_key)
- `table:regularisation_lignes` -> `table:regularisations_charges` [table_table]  (foreign_key)
- `table:regularisations_charges` -> `table:locataires` [table_table]  (foreign_key)
- `table:restitutions_dg` -> `table:locataires` [table_table]  (foreign_key)
- `table:restitutions_dg_new` -> `table:locataires` [table_table]  (foreign_key)
- `table:sinistres` -> `table:biens` [table_table]  (foreign_key)
- `table:travaux` -> `table:biens` [table_table]  (foreign_key)
- `table:versements_gestionnaire` -> `table:biens` [table_table]  (foreign_key)
- `table:versements_gestionnaire` -> `table:locataires` [table_table]  (foreign_key)
- `template:templates/_alertes_bien_tab.html` -> `endpoint:dashboard.alertes_page` [template_endpoint]  (url_for)
- `template:templates/_bandeau_ia_statut.html` -> `endpoint:static` [template_endpoint]  (url_for)
- `template:templates/_controle_relationnel_documents.html` -> `endpoint:biens.biens_modifier` [template_endpoint]  (url_for)
- `template:templates/_controle_relationnel_documents.html` -> `endpoint:documents.documents_modifier` [template_endpoint]  (url_for)
- `template:templates/_controle_relationnel_documents.html` -> `endpoint:documents.documents_rattacher_locataire` [template_endpoint]  (url_for)
- `template:templates/_controle_relationnel_documents.html` -> `endpoint:locataires.locataires_modifier` [template_endpoint]  (url_for)
- `template:templates/_documents_niveau3_tab.html` -> `endpoint:documents.documents_apercu_niveau3` [template_endpoint]  (url_for)
- `template:templates/_documents_niveau3_tab.html` -> `endpoint:documents.documents_importer_formulaire` [template_endpoint]  (url_for)
- `template:templates/_documents_niveau3_tab.html` -> `endpoint:documents.documents_rattacher_locataire` [template_endpoint]  (url_for)
- `template:templates/_documents_niveau3_tab.html` -> `endpoint:documents.documents_telecharger_niveau3` [template_endpoint]  (url_for)
- `template:templates/_documents_niveau3_tab.html` -> `endpoint:recherche_documents.recherche_documents` [template_endpoint]  (url_for)
- `template:templates/_documents_widget.html` -> `endpoint:documents.documents_ajouter` [template_endpoint]  (url_for)
- `template:templates/_documents_widget.html` -> `endpoint:documents.documents_importer_formulaire` [template_endpoint]  (url_for)
- `template:templates/_documents_widget.html` -> `endpoint:documents.documents_modifier` [template_endpoint]  (url_for)
- `template:templates/_documents_widget.html` -> `endpoint:documents.documents_supprimer` [template_endpoint]  (url_for)
- `template:templates/_documents_widget.html` -> `endpoint:documents.documents_telecharger` [template_endpoint]  (url_for)
- `template:templates/acte_reconduction_tacite_apercu.html` -> `endpoint:baux.acte_reconduction_tacite_enregistrer` [template_endpoint]  (url_for)
- `template:templates/acte_reconduction_tacite_apercu.html` -> `endpoint:baux.acte_reconduction_tacite_telecharger` [template_endpoint]  (url_for)
- `template:templates/acte_reconduction_tacite_apercu.html` -> `endpoint:baux.bail_renouveler` [template_endpoint]  (url_for)
- `template:templates/acte_reconduction_tacite_apercu.html` -> `endpoint:locataires.locataires_modifier` [template_endpoint]  (url_for)
- `template:templates/alertes_bail.html` -> `endpoint:locatif.alertes_bail_desactiver` [template_endpoint]  (url_for)
- `template:templates/alertes_bail.html` -> `endpoint:locatif.alertes_bail_email` [template_endpoint]  (url_for)
- `template:templates/alertes_bail.html` -> `endpoint:parametres.parametres_smtp` [template_endpoint]  (url_for)
- `template:templates/archives.html` -> `endpoint:parametres.archives_restaurer` [template_endpoint]  (url_for)
- `template:templates/artisans_form.html` -> `endpoint:artisans.artisans_liste` [template_endpoint]  (url_for)
- `template:templates/artisans_form.html` -> `endpoint:documents.documents_liste` [template_endpoint]  (url_for)
- `template:templates/artisans_liste.html` -> `endpoint:artisans.artisans_ajouter` [template_endpoint]  (url_for)
- `template:templates/artisans_liste.html` -> `endpoint:artisans.artisans_intervention` [template_endpoint]  (url_for)
- `template:templates/artisans_liste.html` -> `endpoint:artisans.artisans_liste` [template_endpoint]  (url_for)
- `template:templates/artisans_liste.html` -> `endpoint:artisans.artisans_modifier` [template_endpoint]  (url_for)
- `template:templates/artisans_liste.html` -> `endpoint:artisans.artisans_supprimer` [template_endpoint]  (url_for)
- `template:templates/artisans_liste.html` -> `endpoint:documents.documents_liste` [template_endpoint]  (url_for)
- `template:templates/avis_apercu.html` -> `endpoint:locatif.avis_envoyer_email` [template_endpoint]  (url_for)
- `template:templates/avis_apercu.html` -> `endpoint:locatif.avis_pdf` [template_endpoint]  (url_for)
- `template:templates/avis_envoyer_mois.html` -> `endpoint:locatif.avis_liste` [template_endpoint]  (url_for)
- `template:templates/avis_envoyer_mois.html` -> `endpoint:parametres.parametres_smtp` [template_endpoint]  (url_for)
- `template:templates/avis_liste.html` -> `endpoint:locatif.avis_apercu` [template_endpoint]  (url_for)
- `template:templates/backup.html` -> `endpoint:parametres.backup_telecharger` [template_endpoint]  (url_for)
- `template:templates/bail_import_form.html` -> `endpoint:baux.baux_liste` [template_endpoint]  (url_for)
- `template:templates/bail_modifier_brouillon.html` -> `endpoint:baux.baux_liste` [template_endpoint]  (url_for)
- `template:templates/bail_renouveler.html` -> `endpoint:locataires.locataires_modifier` [template_endpoint]  (url_for)
- `template:templates/base.html` -> `endpoint:biens.biens_liste` [template_endpoint]  (url_for)
- `template:templates/base.html` -> `endpoint:comptabilite.alertes` [template_endpoint]  (url_for)
- `template:templates/base.html` -> `endpoint:comptabilite.categories_comptables_lecture` [template_endpoint]  (url_for)
- `template:templates/base.html` -> `endpoint:comptabilite.cockpit_pre_comptabilite_hub` [template_endpoint]  (url_for)
- `template:templates/base.html` -> `endpoint:comptabilite.dashboard` [template_endpoint]  (url_for)
- `template:templates/base.html` -> `endpoint:comptabilite.rapprochements_liste` [template_endpoint]  (url_for)
- `template:templates/base.html` -> `endpoint:comptabilite.vue_bien_hub` [template_endpoint]  (url_for)
- `template:templates/base.html` -> `endpoint:comptabilite.vue_entite_hub` [template_endpoint]  (url_for)
- `template:templates/base.html` -> `endpoint:dashboard.index` [template_endpoint]  (url_for)
- `template:templates/base.html` -> `endpoint:dashboard.recherche` [template_endpoint]  (url_for)
- `template:templates/base.html` -> `endpoint:dashboard.tresorerie` [template_endpoint]  (url_for)
- `template:templates/base.html` -> `endpoint:depenses.depenses_liste` [template_endpoint]  (url_for)
- `template:templates/base.html` -> `endpoint:documents.documents_liste` [template_endpoint]  (url_for)
- `template:templates/base.html` -> `endpoint:fiscal.fiscal_hub` [template_endpoint]  (url_for)
- `template:templates/base.html` -> `endpoint:fiscal.rentabilite_liste` [template_endpoint]  (url_for)
- `template:templates/base.html` -> `endpoint:flux.flux_generer` [template_endpoint]  (url_for)
- `template:templates/base.html` -> `endpoint:flux.flux_liste` [template_endpoint]  (url_for)
- `template:templates/base.html` -> `endpoint:flux.quittances_liste` [template_endpoint]  (url_for)
- `template:templates/base.html` -> `endpoint:gestionnaires.gestionnaires_liste` [template_endpoint]  (url_for)
- `template:templates/base.html` -> `endpoint:juridique.indices_hub` [template_endpoint]  (url_for)
- `template:templates/base.html` -> `endpoint:locataires.locataires_liste` [template_endpoint]  (url_for)
- `template:templates/base.html` -> `endpoint:locatif.avis_liste` [template_endpoint]  (url_for)
- `template:templates/base.html` -> `endpoint:locatif.conges_liste` [template_endpoint]  (url_for)
- `template:templates/base.html` -> `endpoint:locatif.contentieux_liste` [template_endpoint]  (url_for)
- `template:templates/base.html` -> `endpoint:locatif.dg_liste` [template_endpoint]  (url_for)
- `template:templates/base.html` -> `endpoint:locatif.rapports_liste` [template_endpoint]  (url_for)
- `template:templates/base.html` -> `endpoint:locatif.regularisation_liste` [template_endpoint]  (url_for)
- `template:templates/base.html` -> `endpoint:locatif.relances_liste` [template_endpoint]  (url_for)
- `template:templates/base.html` -> `endpoint:locatif.revision_liste` [template_endpoint]  (url_for)
- `template:templates/base.html` -> `endpoint:parametres.parametres_hub` [template_endpoint]  (url_for)
- `template:templates/base.html` -> `endpoint:rapprochement.rapprochement` [template_endpoint]  (url_for)
- `template:templates/base.html` -> `endpoint:societes.societes_liste` [template_endpoint]  (url_for)
- `template:templates/base.html` -> `endpoint:syndics.syndics_liste` [template_endpoint]  (url_for)
- `template:templates/baux_global.html` -> `endpoint:baux.bail_apercu` [template_endpoint]  (url_for)
- `template:templates/baux_global.html` -> `endpoint:baux.bail_signer` [template_endpoint]  (url_for)
- `template:templates/baux_global.html` -> `endpoint:baux.bail_telecharger` [template_endpoint]  (url_for)
- `template:templates/baux_global.html` -> `endpoint:baux.baux_global` [template_endpoint]  (url_for)
- `template:templates/baux_global.html` -> `endpoint:baux.baux_liste` [template_endpoint]  (url_for)
- `template:templates/baux_liste.html` -> `endpoint:baux.bail_apercu` [template_endpoint]  (url_for)
- `template:templates/baux_liste.html` -> `endpoint:baux.bail_archiver` [template_endpoint]  (url_for)
- `template:templates/baux_liste.html` -> `endpoint:baux.bail_modifier` [template_endpoint]  (url_for)
- `template:templates/baux_liste.html` -> `endpoint:baux.bail_signer` [template_endpoint]  (url_for)
- `template:templates/baux_liste.html` -> `endpoint:baux.bail_supprimer` [template_endpoint]  (url_for)
- `template:templates/baux_liste.html` -> `endpoint:baux.bail_telecharger` [template_endpoint]  (url_for)
- `template:templates/baux_liste.html` -> `endpoint:baux.bail_upload_fichier` [template_endpoint]  (url_for)
- `template:templates/baux_liste.html` -> `endpoint:baux.bail_voir_fichier` [template_endpoint]  (url_for)
- `template:templates/baux_liste.html` -> `endpoint:baux.baux_apercu_ephemere` [template_endpoint]  (url_for)
- `template:templates/baux_liste.html` -> `endpoint:baux.baux_enregistrer_brouillon` [template_endpoint]  (url_for)
- `template:templates/baux_liste.html` -> `endpoint:baux.baux_importer` [template_endpoint]  (url_for)
- `template:templates/baux_liste.html` -> `endpoint:baux.baux_telecharger_ephemere` [template_endpoint]  (url_for)
- `template:templates/baux_liste.html` -> `endpoint:locataires.locataires_liste` [template_endpoint]  (url_for)
- `template:templates/baux_liste.html` -> `endpoint:locataires.telecharger_document_locataire` [template_endpoint]  (url_for)
- `template:templates/bien_checklist_documents.html` -> `endpoint:biens.bien_checklist_documents` [template_endpoint]  (url_for)
- `template:templates/bien_checklist_documents.html` -> `endpoint:biens.biens_liste` [template_endpoint]  (url_for)
- `template:templates/bien_checklist_documents.html` -> `endpoint:biens.biens_modifier` [template_endpoint]  (url_for)
- `template:templates/bien_entretien.html` -> `endpoint:biens.bien_entretien_ajouter` [template_endpoint]  (url_for)
- `template:templates/bien_entretien.html` -> `endpoint:biens.bien_entretien_fait` [template_endpoint]  (url_for)
- `template:templates/bien_entretien.html` -> `endpoint:biens.bien_entretien_supprimer` [template_endpoint]  (url_for)
- `template:templates/bien_entretien.html` -> `endpoint:biens.bien_historique` [template_endpoint]  (url_for)
- `template:templates/bien_historique.html` -> `endpoint:biens.biens_liste` [template_endpoint]  (url_for)
- `template:templates/bien_historique.html` -> `endpoint:flux.flux_liste` [template_endpoint]  (url_for)
- `template:templates/bien_historique.html` -> `endpoint:locataires.locataires_ajouter` [template_endpoint]  (url_for)
- `template:templates/bien_historique.html` -> `endpoint:locataires.locataires_modifier` [template_endpoint]  (url_for)
- `template:templates/bien_historique.html` -> `endpoint:locatif.dg_restitution` [template_endpoint]  (url_for)
- `template:templates/bien_photos.html` -> `endpoint:biens.bien_historique` [template_endpoint]  (url_for)
- `template:templates/bien_photos.html` -> `endpoint:biens.bien_photo_afficher` [template_endpoint]  (url_for)
- `template:templates/bien_photos.html` -> `endpoint:biens.bien_photo_modifier` [template_endpoint]  (url_for)
- `template:templates/bien_photos.html` -> `endpoint:biens.bien_photo_supprimer` [template_endpoint]  (url_for)
- `template:templates/bien_photos.html` -> `endpoint:biens.bien_photos` [template_endpoint]  (url_for)
- `template:templates/bien_photos.html` -> `endpoint:biens.bien_photos_upload` [template_endpoint]  (url_for)
- `template:templates/biens_form.html` -> `endpoint:biens.bien_checklist_documents` [template_endpoint]  (url_for)
- `template:templates/biens_form.html` -> `endpoint:biens.bien_entretien` [template_endpoint]  (url_for)
- `template:templates/biens_form.html` -> `endpoint:biens.bien_exporter_dossier` [template_endpoint]  (url_for)
- `template:templates/biens_form.html` -> `endpoint:biens.bien_photos` [template_endpoint]  (url_for)
- `template:templates/biens_form.html` -> `endpoint:biens.bien_timeline` [template_endpoint]  (url_for)
- `template:templates/biens_form.html` -> `endpoint:biens.biens_liste` [template_endpoint]  (url_for)
- `template:templates/biens_form.html` -> `endpoint:biens.biens_modifier` [template_endpoint]  (url_for)
- `template:templates/biens_form.html` -> `endpoint:comptabilite.vue_bien` [template_endpoint]  (url_for)
- `template:templates/biens_form.html` -> `endpoint:edl.edl_liste` [template_endpoint]  (url_for)
- `template:templates/biens_form.html` -> `endpoint:gestionnaires.biens_gestionnaires_delier` [template_endpoint]  (url_for)
- `template:templates/biens_form.html` -> `endpoint:gestionnaires.biens_gestionnaires_lier` [template_endpoint]  (url_for)
- `template:templates/biens_form.html` -> `endpoint:gestionnaires.gestionnaire_detail` [template_endpoint]  (url_for)
- `template:templates/biens_form.html` -> `endpoint:gestionnaires.gestionnaires_ajouter` [template_endpoint]  (url_for)
- `template:templates/biens_form.html` -> `endpoint:gestionnaires.gestionnaires_liste` [template_endpoint]  (url_for)
- `template:templates/biens_form.html` -> `endpoint:locataires.locataires_modifier` [template_endpoint]  (url_for)
- `template:templates/biens_form.html` -> `endpoint:locatif.regularisation_liste` [template_endpoint]  (url_for)
- `template:templates/biens_form.html` -> `endpoint:syndics.biens_syndics_delier` [template_endpoint]  (url_for)
- `template:templates/biens_form.html` -> `endpoint:syndics.biens_syndics_lier` [template_endpoint]  (url_for)
- `template:templates/biens_form.html` -> `endpoint:syndics.syndic_detail` [template_endpoint]  (url_for)
- `template:templates/biens_form.html` -> `endpoint:syndics.syndics_ajouter` [template_endpoint]  (url_for)
- `template:templates/biens_form.html` -> `endpoint:syndics.syndics_liste` [template_endpoint]  (url_for)
- `template:templates/biens_liste.html` -> `endpoint:biens.bien_historique` [template_endpoint]  (url_for)
- `template:templates/biens_liste.html` -> `endpoint:biens.bien_photos` [template_endpoint]  (url_for)
- `template:templates/biens_liste.html` -> `endpoint:biens.biens_ajouter` [template_endpoint]  (url_for)
- `template:templates/biens_liste.html` -> `endpoint:biens.biens_liste` [template_endpoint]  (url_for)
- `template:templates/biens_liste.html` -> `endpoint:biens.biens_modifier` [template_endpoint]  (url_for)
- `template:templates/biens_liste.html` -> `endpoint:biens.biens_supprimer` [template_endpoint]  (url_for)
- `template:templates/biens_timeline.html` -> `endpoint:biens.bien_exporter_dossier` [template_endpoint]  (url_for)
- `template:templates/biens_timeline.html` -> `endpoint:biens.biens_liste` [template_endpoint]  (url_for)
- `template:templates/biens_timeline.html` -> `endpoint:biens.biens_modifier` [template_endpoint]  (url_for)
- `template:templates/cartographie_graphe.html` -> `endpoint:parametres.cartographie_graphe` [template_endpoint]  (url_for)
- `template:templates/cartographie_graphe.html` -> `endpoint:static` [template_endpoint]  (url_for)
- `template:templates/categories_comptables.html` -> `endpoint:comptabilite.comptabilite_controle_vue` [template_endpoint]  (url_for)
- `template:templates/communication_form.html` -> `endpoint:communications.communications_liste` [template_endpoint]  (url_for)
- `template:templates/communications_liste.html` -> `endpoint:communications.communication_ajouter` [template_endpoint]  (url_for)
- `template:templates/communications_liste.html` -> `endpoint:communications.communication_supprimer` [template_endpoint]  (url_for)
- `template:templates/communications_liste.html` -> `endpoint:communications.communications_liste` [template_endpoint]  (url_for)
- `template:templates/communications_liste.html` -> `endpoint:flux.quittance_apercu` [template_endpoint]  (url_for)
- `template:templates/comptabilite_alertes.html` -> `endpoint:biens.biens_modifier` [template_endpoint]  (url_for)
- `template:templates/comptabilite_alertes.html` -> `endpoint:comptabilite.alertes` [template_endpoint]  (url_for)
- `template:templates/comptabilite_alertes.html` -> `endpoint:comptabilite.dashboard` [template_endpoint]  (url_for)
- `template:templates/comptabilite_alertes.html` -> `endpoint:comptabilite.rapprochement_generique_vue` [template_endpoint]  (url_for)
- `template:templates/comptabilite_alertes.html` -> `endpoint:depenses.depense_modifier` [template_endpoint]  (url_for)
- `template:templates/comptabilite_alertes.html` -> `endpoint:flux.flux_liste` [template_endpoint]  (url_for)
- `template:templates/comptabilite_alertes.html` -> `endpoint:gestionnaires.gestionnaire_detail` [template_endpoint]  (url_for)
- `template:templates/comptabilite_alertes.html` -> `endpoint:locataires.locataires_modifier` [template_endpoint]  (url_for)
- `template:templates/comptabilite_alertes.html` -> `endpoint:syndics.syndic_detail` [template_endpoint]  (url_for)
- `template:templates/comptabilite_bien.html` -> `endpoint:biens.biens_modifier` [template_endpoint]  (url_for)
- `template:templates/comptabilite_bien.html` -> `endpoint:comptabilite.dashboard` [template_endpoint]  (url_for)
- `template:templates/comptabilite_bien.html` -> `endpoint:comptabilite.rapprochement_generique_vue` [template_endpoint]  (url_for)
- `template:templates/comptabilite_bien.html` -> `endpoint:comptabilite.vue_bien_hub` [template_endpoint]  (url_for)
- `template:templates/comptabilite_bien.html` -> `endpoint:comptabilite.vue_entite` [template_endpoint]  (url_for)
- `template:templates/comptabilite_bien.html` -> `endpoint:depenses.depense_modifier` [template_endpoint]  (url_for)
- `template:templates/comptabilite_bien.html` -> `endpoint:documents.documents_modifier` [template_endpoint]  (url_for)
- `template:templates/comptabilite_bien.html` -> `endpoint:gestionnaires.gestionnaire_detail` [template_endpoint]  (url_for)
- `template:templates/comptabilite_bien.html` -> `endpoint:locataires.locataires_modifier` [template_endpoint]  (url_for)
- `template:templates/comptabilite_bien.html` -> `endpoint:syndics.syndic_detail` [template_endpoint]  (url_for)
- `template:templates/comptabilite_bien_hub.html` -> `endpoint:comptabilite.dashboard` [template_endpoint]  (url_for)
- `template:templates/comptabilite_bien_hub.html` -> `endpoint:comptabilite.vue_bien` [template_endpoint]  (url_for)
- `template:templates/comptabilite_bien_hub.html` -> `endpoint:comptabilite.vue_bien_hub` [template_endpoint]  (url_for)
- `template:templates/comptabilite_cockpit.html` -> `endpoint:biens.biens_modifier` [template_endpoint]  (url_for)
- `template:templates/comptabilite_cockpit.html` -> `endpoint:comptabilite.alertes` [template_endpoint]  (url_for)
- `template:templates/comptabilite_cockpit.html` -> `endpoint:comptabilite.cockpit_appliquer_suggestion_releve_bancaire` [template_endpoint]  (url_for)
- `template:templates/comptabilite_cockpit.html` -> `endpoint:comptabilite.cockpit_pre_comptabilite_hub` [template_endpoint]  (url_for)
- `template:templates/comptabilite_cockpit.html` -> `endpoint:comptabilite.cockpit_rattacher_releve_bancaire` [template_endpoint]  (url_for)
- `template:templates/comptabilite_cockpit.html` -> `endpoint:comptabilite.dashboard` [template_endpoint]  (url_for)
- `template:templates/comptabilite_cockpit.html` -> `endpoint:comptabilite.rapprochement_generique_vue` [template_endpoint]  (url_for)
- `template:templates/comptabilite_cockpit.html` -> `endpoint:comptabilite.rapprochements_liste` [template_endpoint]  (url_for)
- `template:templates/comptabilite_cockpit.html` -> `endpoint:comptabilite.socle_comptes_exercices` [template_endpoint]  (url_for)
- `template:templates/comptabilite_cockpit.html` -> `endpoint:comptabilite.vue_entite` [template_endpoint]  (url_for)
- `template:templates/comptabilite_cockpit.html` -> `endpoint:documents.documents_liste` [template_endpoint]  (url_for)
- `template:templates/comptabilite_controle.html` -> `endpoint:biens.biens_modifier` [template_endpoint]  (url_for)
- `template:templates/comptabilite_controle.html` -> `endpoint:comptabilite.comptabilite_controle_export_csv` [template_endpoint]  (url_for)
- `template:templates/comptabilite_controle.html` -> `endpoint:comptabilite.comptabilite_controle_vue` [template_endpoint]  (url_for)
- `template:templates/comptabilite_controle.html` -> `endpoint:comptabilite.dashboard` [template_endpoint]  (url_for)
- `template:templates/comptabilite_controle.html` -> `endpoint:comptabilite.rapprochement_generique_vue` [template_endpoint]  (url_for)
- `template:templates/comptabilite_controle.html` -> `endpoint:comptabilite.vue_entite_hub` [template_endpoint]  (url_for)
- `template:templates/comptabilite_controle.html` -> `endpoint:depenses.depense_modifier` [template_endpoint]  (url_for)
- `template:templates/comptabilite_controle.html` -> `endpoint:depenses.depenses_liste` [template_endpoint]  (url_for)
- `template:templates/comptabilite_controle.html` -> `endpoint:gestionnaires.gestionnaire_detail` [template_endpoint]  (url_for)
- `template:templates/comptabilite_controle.html` -> `endpoint:locataires.locataires_modifier` [template_endpoint]  (url_for)
- `template:templates/comptabilite_controle.html` -> `endpoint:syndics.syndic_detail` [template_endpoint]  (url_for)
- `template:templates/comptabilite_dashboard.html` -> `endpoint:comptabilite.alertes` [template_endpoint]  (url_for)
- `template:templates/comptabilite_dashboard.html` -> `endpoint:comptabilite.categories_comptables_lecture` [template_endpoint]  (url_for)
- `template:templates/comptabilite_dashboard.html` -> `endpoint:comptabilite.cockpit_pre_comptabilite_hub` [template_endpoint]  (url_for)
- `template:templates/comptabilite_dashboard.html` -> `endpoint:comptabilite.dashboard` [template_endpoint]  (url_for)
- `template:templates/comptabilite_dashboard.html` -> `endpoint:comptabilite.rapprochements_liste` [template_endpoint]  (url_for)
- `template:templates/comptabilite_dashboard.html` -> `endpoint:comptabilite.socle_comptes_exercices` [template_endpoint]  (url_for)
- `template:templates/comptabilite_dashboard.html` -> `endpoint:comptabilite.vue_entite` [template_endpoint]  (url_for)
- `template:templates/comptabilite_dashboard.html` -> `endpoint:comptabilite.vue_entite_hub` [template_endpoint]  (url_for)
- `template:templates/comptabilite_entite_hub.html` -> `endpoint:comptabilite.dashboard` [template_endpoint]  (url_for)
- `template:templates/comptabilite_entite_hub.html` -> `endpoint:comptabilite.vue_entite` [template_endpoint]  (url_for)
- `template:templates/comptabilite_entite_hub.html` -> `endpoint:comptabilite.vue_entite_hub` [template_endpoint]  (url_for)
- `template:templates/comptabilite_rapprochements_liste.html` -> `endpoint:comptabilite.dashboard` [template_endpoint]  (url_for)
- `template:templates/comptabilite_rapprochements_liste.html` -> `endpoint:comptabilite.rapprochement_generique_vue` [template_endpoint]  (url_for)
- `template:templates/comptabilite_rapprochements_liste.html` -> `endpoint:comptabilite.rapprochements_liste` [template_endpoint]  (url_for)
- `template:templates/comptabilite_socle.html` -> `endpoint:comptabilite.dashboard` [template_endpoint]  (url_for)
- `template:templates/comptabilite_socle.html` -> `endpoint:comptabilite.socle_comptes_exercices` [template_endpoint]  (url_for)
- `template:templates/comptabilite_socle.html` -> `endpoint:comptabilite.socle_initialiser_2026` [template_endpoint]  (url_for)
- `template:templates/comptabilite_socle.html` -> `endpoint:comptabilite.socle_modifier_exercice` [template_endpoint]  (url_for)
- `template:templates/conge_detail.html` -> `endpoint:locataires.locataire_sortie` [template_endpoint]  (url_for)
- `template:templates/conge_detail.html` -> `endpoint:locatif.conge_toggle_checklist` [template_endpoint]  (url_for)
- `template:templates/conge_detail.html` -> `endpoint:locatif.conges_liste` [template_endpoint]  (url_for)
- `template:templates/conges_liste.html` -> `endpoint:locatif.conge_detail` [template_endpoint]  (url_for)
- `template:templates/conges_liste.html` -> `endpoint:locatif.locataire_detail` [template_endpoint]  (url_for)
- `template:templates/contentieux_detail.html` -> `endpoint:locatif.contentieux_ajouter_action` [template_endpoint]  (url_for)
- `template:templates/contentieux_detail.html` -> `endpoint:locatif.contentieux_clore` [template_endpoint]  (url_for)
- `template:templates/contentieux_detail.html` -> `endpoint:locatif.contentieux_escalader` [template_endpoint]  (url_for)
- `template:templates/contentieux_detail.html` -> `endpoint:locatif.contentieux_liste` [template_endpoint]  (url_for)
- `template:templates/contentieux_liste.html` -> `endpoint:locatif.contentieux_clore` [template_endpoint]  (url_for)
- `template:templates/contentieux_liste.html` -> `endpoint:locatif.contentieux_detail` [template_endpoint]  (url_for)
- `template:templates/controle_bascule.html` -> `endpoint:biens.biens_modifier` [template_endpoint]  (url_for)
- `template:templates/controle_bascule.html` -> `endpoint:parametres.controle_bascule` [template_endpoint]  (url_for)
- `template:templates/controle_bascule.html` -> `endpoint:parametres.saisie_guidee` [template_endpoint]  (url_for)
- `template:templates/depense_form.html` -> `endpoint:depenses.depense_ajouter` [template_endpoint]  (url_for)
- `template:templates/depense_form.html` -> `endpoint:depenses.depense_modifier` [template_endpoint]  (url_for)
- `template:templates/depense_form.html` -> `endpoint:depenses.depenses_liste` [template_endpoint]  (url_for)
- `template:templates/depenses_liste.html` -> `endpoint:depenses.depense_ajouter` [template_endpoint]  (url_for)
- `template:templates/depenses_liste.html` -> `endpoint:depenses.depense_modifier` [template_endpoint]  (url_for)
- `template:templates/depenses_liste.html` -> `endpoint:depenses.depense_supprimer` [template_endpoint]  (url_for)
- `template:templates/depenses_liste.html` -> `endpoint:depenses.depenses_liste` [template_endpoint]  (url_for)
- `template:templates/depenses_liste.html` -> `endpoint:rapprochement.rapprochement` [template_endpoint]  (url_for)
- `template:templates/dg_lettre_restitution.html` -> `endpoint:locatif.dg_lettre_restitution_pdf` [template_endpoint]  (url_for)
- `template:templates/dg_lettre_restitution.html` -> `endpoint:locatif.dg_restitution` [template_endpoint]  (url_for)
- `template:templates/dg_liste.html` -> `endpoint:locatif.dg_lettre_restitution` [template_endpoint]  (url_for)
- `template:templates/dg_liste.html` -> `endpoint:locatif.dg_restitution` [template_endpoint]  (url_for)
- `template:templates/dg_liste.html` -> `endpoint:locatif.dg_restitution_apercu` [template_endpoint]  (url_for)
- `template:templates/dg_restitution_apercu.html` -> `endpoint:locatif.dg_restitution_pdf` [template_endpoint]  (url_for)
- `template:templates/dg_restitution_form.html` -> `endpoint:locatif.dg_lettre_restitution` [template_endpoint]  (url_for)
- `template:templates/dg_restitution_form.html` -> `endpoint:locatif.dg_liste` [template_endpoint]  (url_for)
- `template:templates/dg_restitution_form.html` -> `endpoint:locatif.dg_restitution_apercu` [template_endpoint]  (url_for)
- `template:templates/documents_archivage.html` -> `endpoint:documents.documents_archivage` [template_endpoint]  (url_for)
- `template:templates/documents_archivage.html` -> `endpoint:documents.documents_archiver_multiple` [template_endpoint]  (url_for)
- `template:templates/documents_archivage.html` -> `endpoint:documents.documents_archiver_prudent` [template_endpoint]  (url_for)
- `template:templates/documents_archivage.html` -> `endpoint:documents.documents_liste` [template_endpoint]  (url_for)
- `template:templates/documents_archivage.html` -> `endpoint:documents.documents_sans_date` [template_endpoint]  (url_for)
- `template:templates/documents_form.html` -> `endpoint:documents.documents_apercu_niveau3` [template_endpoint]  (url_for)
- `template:templates/documents_form.html` -> `endpoint:documents.documents_liste` [template_endpoint]  (url_for)
- `template:templates/documents_form.html` -> `endpoint:documents.documents_telecharger` [template_endpoint]  (url_for)
- `template:templates/documents_form.html` -> `endpoint:static` [template_endpoint]  (url_for)
- `template:templates/documents_import_formulaire.html` -> `endpoint:documents.documents_importer_analyser` [template_endpoint]  (url_for)
- `template:templates/documents_import_formulaire.html` -> `endpoint:documents.documents_liste` [template_endpoint]  (url_for)
- `template:templates/documents_import_preview.html` -> `endpoint:documents.documents_importer_formulaire` [template_endpoint]  (url_for)
- `template:templates/documents_import_preview.html` -> `endpoint:documents.documents_importer_preview_fichier` [template_endpoint]  (url_for)
- `template:templates/documents_import_preview.html` -> `endpoint:documents.documents_importer_sauvegarder` [template_endpoint]  (url_for)
- `template:templates/documents_import_preview.html` -> `endpoint:documents.documents_liste` [template_endpoint]  (url_for)
- `template:templates/documents_liste.html` -> `endpoint:documents.documents_ajouter` [template_endpoint]  (url_for)
- `template:templates/documents_liste.html` -> `endpoint:documents.documents_apercu_niveau3` [template_endpoint]  (url_for)
- `template:templates/documents_liste.html` -> `endpoint:documents.documents_archivage` [template_endpoint]  (url_for)
- `template:templates/documents_liste.html` -> `endpoint:documents.documents_desarchiver` [template_endpoint]  (url_for)
- `template:templates/documents_liste.html` -> `endpoint:documents.documents_liste` [template_endpoint]  (url_for)
- `template:templates/documents_liste.html` -> `endpoint:documents.documents_modifier` [template_endpoint]  (url_for)
- `template:templates/documents_liste.html` -> `endpoint:documents.documents_sans_date` [template_endpoint]  (url_for)
- `template:templates/documents_liste.html` -> `endpoint:documents.documents_supprimer` [template_endpoint]  (url_for)
- `template:templates/documents_liste.html` -> `endpoint:documents.documents_telecharger` [template_endpoint]  (url_for)
- `template:templates/documents_liste.html` -> `endpoint:documents.documents_telecharger_niveau3` [template_endpoint]  (url_for)
- `template:templates/documents_sans_date.html` -> `endpoint:documents.documents_archivage` [template_endpoint]  (url_for)
- `template:templates/documents_sans_date.html` -> `endpoint:documents.documents_liste` [template_endpoint]  (url_for)
- `template:templates/echeances.html` -> `endpoint:documents.documents_liste` [template_endpoint]  (url_for)
- `template:templates/echeances.html` -> `endpoint:documents.documents_modifier` [template_endpoint]  (url_for)
- `template:templates/echeances.html` -> `endpoint:locatif.alertes_bail` [template_endpoint]  (url_for)
- `template:templates/echeances.html` -> `endpoint:locatif.relance_apercu` [template_endpoint]  (url_for)
- `template:templates/echeances.html` -> `endpoint:locatif.relances_liste` [template_endpoint]  (url_for)
- `template:templates/echeances.html` -> `endpoint:travaux.travaux_liste` [template_endpoint]  (url_for)
- `template:templates/echeances.html` -> `endpoint:travaux.travaux_modifier` [template_endpoint]  (url_for)
- `template:templates/echeancier.html` -> `endpoint:biens.biens_modifier` [template_endpoint]  (url_for)
- `template:templates/echeancier.html` -> `endpoint:dashboard.alertes_echeancier` [template_endpoint]  (url_for)
- `template:templates/echeancier.html` -> `endpoint:dashboard.alertes_page` [template_endpoint]  (url_for)
- `template:templates/echeancier.html` -> `endpoint:documents.documents_apercu_niveau3` [template_endpoint]  (url_for)
- `template:templates/edl_comparaison.html` -> `endpoint:edl.edl_liste` [template_endpoint]  (url_for)
- `template:templates/edl_detail.html` -> `endpoint:edl.edl_liste` [template_endpoint]  (url_for)
- `template:templates/edl_detail.html` -> `endpoint:edl.edl_valider` [template_endpoint]  (url_for)
- `template:templates/edl_detail.html` -> `endpoint:edl.telecharger_document_edl` [template_endpoint]  (url_for)
- `template:templates/edl_liste.html` -> `endpoint:biens.biens_modifier` [template_endpoint]  (url_for)
- `template:templates/edl_liste.html` -> `endpoint:edl.edl_detail` [template_endpoint]  (url_for)
- `template:templates/edl_liste.html` -> `endpoint:edl.edl_nouveau` [template_endpoint]  (url_for)
- `template:templates/edl_nouveau.html` -> `endpoint:edl.edl_liste` [template_endpoint]  (url_for)
- `template:templates/export.html` -> `endpoint:dashboard.export_excel` [template_endpoint]  (url_for)
- `template:templates/fiscal_2072.html` -> `endpoint:fiscal.fiscal_2072` [template_endpoint]  (url_for)
- `template:templates/fiscal_2072.html` -> `endpoint:fiscal.fiscal_2072_attestation` [template_endpoint]  (url_for)
- `template:templates/fiscal_2072.html` -> `endpoint:fiscal.fiscal_preparation` [template_endpoint]  (url_for)
- `template:templates/fiscal_2072.html` -> `endpoint:fiscal.fiscal_synthese` [template_endpoint]  (url_for)
- `template:templates/fiscal_2072_attestation.html` -> `endpoint:fiscal.fiscal_2072` [template_endpoint]  (url_for)
- `template:templates/fiscal_2072_choix.html` -> `endpoint:fiscal.fiscal_2072` [template_endpoint]  (url_for)
- `template:templates/fiscal_2072_choix.html` -> `endpoint:fiscal.fiscal_synthese` [template_endpoint]  (url_for)
- `template:templates/fiscal_2072_choix.html` -> `endpoint:societes.societes_liste` [template_endpoint]  (url_for)
- `template:templates/fiscal_consolidee.html` -> `endpoint:fiscal.fiscal_2072` [template_endpoint]  (url_for)
- `template:templates/fiscal_consolidee.html` -> `endpoint:fiscal.fiscal_consolidee` [template_endpoint]  (url_for)
- `template:templates/fiscal_consolidee.html` -> `endpoint:fiscal.fiscal_preparation` [template_endpoint]  (url_for)
- `template:templates/fiscal_consolidee.html` -> `endpoint:fiscal.fiscal_synthese` [template_endpoint]  (url_for)
- `template:templates/fiscal_hub.html` -> `endpoint:fiscal.fiscal_2072_choix` [template_endpoint]  (url_for)
- `template:templates/fiscal_hub.html` -> `endpoint:fiscal.fiscal_consolidee` [template_endpoint]  (url_for)
- `template:templates/fiscal_hub.html` -> `endpoint:fiscal.fiscal_preparation` [template_endpoint]  (url_for)
- `template:templates/fiscal_hub.html` -> `endpoint:fiscal.fiscal_synthese` [template_endpoint]  (url_for)
- `template:templates/fiscal_preparation.html` -> `endpoint:comptabilite.alertes` [template_endpoint]  (url_for)
- `template:templates/fiscal_preparation.html` -> `endpoint:comptabilite.cockpit_pre_comptabilite` [template_endpoint]  (url_for)
- `template:templates/fiscal_preparation.html` -> `endpoint:comptabilite.rapprochements_liste` [template_endpoint]  (url_for)
- `template:templates/fiscal_preparation.html` -> `endpoint:comptabilite.socle_comptes_exercices` [template_endpoint]  (url_for)
- `template:templates/fiscal_preparation.html` -> `endpoint:documents.documents_liste` [template_endpoint]  (url_for)
- `template:templates/fiscal_preparation.html` -> `endpoint:fiscal.fiscal_preparation_export` [template_endpoint]  (url_for)
- `template:templates/fiscal_synthese.html` -> `endpoint:biens.biens_liste` [template_endpoint]  (url_for)
- `template:templates/fiscal_synthese.html` -> `endpoint:fiscal.fiscal_2072` [template_endpoint]  (url_for)
- `template:templates/fiscal_synthese.html` -> `endpoint:fiscal.fiscal_synthese` [template_endpoint]  (url_for)
- `template:templates/flux_form.html` -> `endpoint:flux.flux_derapprocher` [template_endpoint]  (url_for)
- `template:templates/flux_form.html` -> `endpoint:flux.flux_liste` [template_endpoint]  (url_for)
- `template:templates/flux_form.html` -> `endpoint:flux.supprimer_document_flux` [template_endpoint]  (url_for)
- `template:templates/flux_form.html` -> `endpoint:flux.telecharger_document_flux` [template_endpoint]  (url_for)
- `template:templates/flux_generer.html` -> `endpoint:flux.flux_liste` [template_endpoint]  (url_for)
- `template:templates/flux_liste.html` -> `endpoint:flux.flux_ajouter` [template_endpoint]  (url_for)
- `template:templates/flux_liste.html` -> `endpoint:flux.flux_derapprocher` [template_endpoint]  (url_for)
- `template:templates/flux_liste.html` -> `endpoint:flux.flux_enregistrer_paiement` [template_endpoint]  (url_for)
- `template:templates/flux_liste.html` -> `endpoint:flux.flux_liste` [template_endpoint]  (url_for)
- `template:templates/flux_liste.html` -> `endpoint:flux.flux_marquer_paye` [template_endpoint]  (url_for)
- `template:templates/flux_liste.html` -> `endpoint:flux.flux_modifier` [template_endpoint]  (url_for)
- `template:templates/flux_liste.html` -> `endpoint:flux.flux_supprimer` [template_endpoint]  (url_for)
- `template:templates/flux_liste.html` -> `endpoint:flux.quittance_apercu` [template_endpoint]  (url_for)
- `template:templates/flux_liste.html` -> `endpoint:locataires.locataires_modifier` [template_endpoint]  (url_for)
- `template:templates/flux_paiement.html` -> `endpoint:flux.flux_liste` [template_endpoint]  (url_for)
- `template:templates/gestion_deleguee_synthese.html` -> `endpoint:biens.biens_liste` [template_endpoint]  (url_for)
- `template:templates/gestion_deleguee_synthese.html` -> `endpoint:biens.biens_modifier` [template_endpoint]  (url_for)
- `template:templates/gestion_deleguee_synthese.html` -> `endpoint:flux.quittance_importee_form` [template_endpoint]  (url_for)
- `template:templates/gestion_deleguee_synthese.html` -> `endpoint:flux.versement_gestionnaire_nouveau` [template_endpoint]  (url_for)
- `template:templates/gestionnaire_detail.html` -> `endpoint:baux.baux_liste` [template_endpoint]  (url_for)
- `template:templates/gestionnaire_detail.html` -> `endpoint:biens.biens_modifier` [template_endpoint]  (url_for)
- `template:templates/gestionnaire_detail.html` -> `endpoint:gestionnaires.biens_gestionnaires_delier` [template_endpoint]  (url_for)
- `template:templates/gestionnaire_detail.html` -> `endpoint:gestionnaires.gestionnaires_liste` [template_endpoint]  (url_for)
- `template:templates/gestionnaire_detail.html` -> `endpoint:gestionnaires.gestionnaires_modifier` [template_endpoint]  (url_for)
- `template:templates/gestionnaire_detail.html` -> `endpoint:gestionnaires.gestionnaires_supprimer` [template_endpoint]  (url_for)
- `template:templates/gestionnaire_detail.html` -> `endpoint:locataires.locataires_modifier` [template_endpoint]  (url_for)
- `template:templates/gestionnaires_form.html` -> `endpoint:gestionnaires.gestionnaire_detail` [template_endpoint]  (url_for)
- `template:templates/gestionnaires_form.html` -> `endpoint:gestionnaires.gestionnaires_liste` [template_endpoint]  (url_for)
- `template:templates/gestionnaires_liste.html` -> `endpoint:gestionnaires.gestionnaire_detail` [template_endpoint]  (url_for)
- `template:templates/gestionnaires_liste.html` -> `endpoint:gestionnaires.gestionnaires_ajouter` [template_endpoint]  (url_for)
- `template:templates/gestionnaires_liste.html` -> `endpoint:gestionnaires.gestionnaires_liste` [template_endpoint]  (url_for)
- `template:templates/gestionnaires_liste.html` -> `endpoint:gestionnaires.gestionnaires_modifier` [template_endpoint]  (url_for)
- `template:templates/gestionnaires_liste.html` -> `endpoint:gestionnaires.gestionnaires_supprimer` [template_endpoint]  (url_for)
- `template:templates/import.html` -> `endpoint:dashboard.import_acemoney` [template_endpoint]  (url_for)
- `template:templates/import.html` -> `endpoint:dashboard.import_qif` [template_endpoint]  (url_for)
- `template:templates/import.html` -> `endpoint:dashboard.import_template` [template_endpoint]  (url_for)
- `template:templates/import.html` -> `endpoint:rapprochement.rapprochement` [template_endpoint]  (url_for)
- `template:templates/import.html` -> `endpoint:rapprochement.rapprochement_upload` [template_endpoint]  (url_for)
- `template:templates/index.html` -> `endpoint:biens.bien_historique` [template_endpoint]  (url_for)
- `template:templates/index.html` -> `endpoint:biens.biens_liste` [template_endpoint]  (url_for)
- `template:templates/index.html` -> `endpoint:flux.flux_liste` [template_endpoint]  (url_for)
- `template:templates/index.html` -> `endpoint:locataires.locataires_liste` [template_endpoint]  (url_for)
- `template:templates/index.html` -> `endpoint:locatif.relances_liste` [template_endpoint]  (url_for)
- `template:templates/indices_commerciaux.html` -> `endpoint:locatif.indice_commercial_ajouter` [template_endpoint]  (url_for)
- `template:templates/indices_commerciaux.html` -> `endpoint:locatif.indice_commercial_supprimer` [template_endpoint]  (url_for)
- `template:templates/indices_commerciaux.html` -> `endpoint:locatif.indices_commerciaux_liste` [template_endpoint]  (url_for)
- `template:templates/indices_hub.html` -> `endpoint:juridique.indices_irl` [template_endpoint]  (url_for)
- `template:templates/indices_hub.html` -> `endpoint:locatif.indices_commerciaux_liste` [template_endpoint]  (url_for)
- `template:templates/indices_irl.html` -> `endpoint:locatif.revision_liste` [template_endpoint]  (url_for)
- `template:templates/journal_audit.html` -> `endpoint:parametres.journal_audit_page` [template_endpoint]  (url_for)
- `template:templates/journal_audit.html` -> `endpoint:parametres.journal_purger` [template_endpoint]  (url_for)
- `template:templates/locataire_dossier_legal.html` -> `endpoint:locataires.locataires_liste` [template_endpoint]  (url_for)
- `template:templates/locataire_dossier_legal.html` -> `endpoint:locataires.locataires_modifier` [template_endpoint]  (url_for)
- `template:templates/locataire_sortie.html` -> `endpoint:edl.edl_comparer` [template_endpoint]  (url_for)
- `template:templates/locataire_sortie.html` -> `endpoint:edl.edl_detail` [template_endpoint]  (url_for)
- `template:templates/locataire_sortie.html` -> `endpoint:edl.edl_liste` [template_endpoint]  (url_for)
- `template:templates/locataire_sortie.html` -> `endpoint:edl.edl_nouveau` [template_endpoint]  (url_for)
- `template:templates/locataire_sortie.html` -> `endpoint:locataires.locataires_liste` [template_endpoint]  (url_for)
- `template:templates/locataire_sortie.html` -> `endpoint:locatif.dg_restitution` [template_endpoint]  (url_for)
- `template:templates/locataire_sortie_bilan.html` -> `endpoint:locataires.locataire_sortie_bilan_pdf` [template_endpoint]  (url_for)
- `template:templates/locataire_sortie_bilan.html` -> `endpoint:locataires.locataires_liste` [template_endpoint]  (url_for)
- `template:templates/locataires_form.html` -> `endpoint:baux.acte_reconduction_tacite_apercu` [template_endpoint]  (url_for)
- `template:templates/locataires_form.html` -> `endpoint:baux.bail_renouveler` [template_endpoint]  (url_for)
- `template:templates/locataires_form.html` -> `endpoint:locataires.locataire_dossier_legal` [template_endpoint]  (url_for)
- `template:templates/locataires_form.html` -> `endpoint:locataires.locataires_liste` [template_endpoint]  (url_for)
- `template:templates/locataires_form.html` -> `endpoint:locataires.locataires_modifier` [template_endpoint]  (url_for)
- `template:templates/locataires_form.html` -> `endpoint:locatif.revision_manuelle` [template_endpoint]  (url_for)
- `template:templates/locataires_liste.html` -> `endpoint:baux.baux_liste` [template_endpoint]  (url_for)
- `template:templates/locataires_liste.html` -> `endpoint:communications.communications_liste` [template_endpoint]  (url_for)
- `template:templates/locataires_liste.html` -> `endpoint:flux.flux_liste` [template_endpoint]  (url_for)
- `template:templates/locataires_liste.html` -> `endpoint:locataires.locataire_sortie` [template_endpoint]  (url_for)
- `template:templates/locataires_liste.html` -> `endpoint:locataires.locataires_ajouter` [template_endpoint]  (url_for)
- `template:templates/locataires_liste.html` -> `endpoint:locataires.locataires_liste` [template_endpoint]  (url_for)
- `template:templates/locataires_liste.html` -> `endpoint:locataires.locataires_modifier` [template_endpoint]  (url_for)
- `template:templates/locataires_liste.html` -> `endpoint:locataires.locataires_supprimer` [template_endpoint]  (url_for)
- `template:templates/modeles_email_form.html` -> `endpoint:parametres.modeles_email_liste` [template_endpoint]  (url_for)
- `template:templates/modeles_email_form.html` -> `endpoint:parametres.modeles_email_reinitialiser` [template_endpoint]  (url_for)
- `template:templates/modeles_email_liste.html` -> `endpoint:parametres.modeles_email_modifier` [template_endpoint]  (url_for)
- `template:templates/modeles_email_liste.html` -> `endpoint:parametres.modeles_email_reinitialiser` [template_endpoint]  (url_for)
- `template:templates/ocr.html` -> `endpoint:flux.flux_liste` [template_endpoint]  (url_for)
- `template:templates/ocr.html` -> `endpoint:rapprochement.rapprochement` [template_endpoint]  (url_for)
- `template:templates/parametres_api_legifrance.html` -> `endpoint:juridique.textes_juridiques_liste` [template_endpoint]  (url_for)
- `template:templates/parametres_gemma.html` -> `endpoint:parametres.parametres_gemma` [template_endpoint]  (url_for)
- `template:templates/parametres_gemma.html` -> `endpoint:parametres.parametres_hub` [template_endpoint]  (url_for)
- `template:templates/parametres_hub.html` -> `endpoint:dashboard.export_page` [template_endpoint]  (url_for)
- `template:templates/parametres_hub.html` -> `endpoint:dashboard.import_excel` [template_endpoint]  (url_for)
- `template:templates/parametres_hub.html` -> `endpoint:juridique.textes_juridiques_liste` [template_endpoint]  (url_for)
- `template:templates/parametres_hub.html` -> `endpoint:parametres.archives_liste` [template_endpoint]  (url_for)
- `template:templates/parametres_hub.html` -> `endpoint:parametres.backup` [template_endpoint]  (url_for)
- `template:templates/parametres_hub.html` -> `endpoint:parametres.cartographie_graphe` [template_endpoint]  (url_for)
- `template:templates/parametres_hub.html` -> `endpoint:parametres.controle_bascule` [template_endpoint]  (url_for)
- `template:templates/parametres_hub.html` -> `endpoint:parametres.journal_audit_page` [template_endpoint]  (url_for)
- `template:templates/parametres_hub.html` -> `endpoint:parametres.modeles_email_liste` [template_endpoint]  (url_for)
- `template:templates/parametres_hub.html` -> `endpoint:parametres.ocr_analyser` [template_endpoint]  (url_for)
- `template:templates/parametres_hub.html` -> `endpoint:parametres.parametres_api_legifrance` [template_endpoint]  (url_for)
- `template:templates/parametres_hub.html` -> `endpoint:parametres.parametres_gemma` [template_endpoint]  (url_for)
- `template:templates/parametres_hub.html` -> `endpoint:parametres.parametres_smtp` [template_endpoint]  (url_for)
- `template:templates/parametres_hub.html` -> `endpoint:parametres.saisie_guidee` [template_endpoint]  (url_for)
- `template:templates/quittance_apercu.html` -> `endpoint:flux.quittance_pdf` [template_endpoint]  (url_for)
- `template:templates/quittance_envoyer.html` -> `endpoint:flux.quittance_apercu` [template_endpoint]  (url_for)
- `template:templates/quittance_envoyer.html` -> `endpoint:flux.quittances_liste` [template_endpoint]  (url_for)
- `template:templates/quittance_envoyer.html` -> `endpoint:parametres.parametres_smtp` [template_endpoint]  (url_for)
- `template:templates/quittance_importee_form.html` -> `endpoint:flux.quittances_liste` [template_endpoint]  (url_for)
- `template:templates/quittance_trimestrielle.html` -> `endpoint:flux.quittance_trimestrielle_pdf` [template_endpoint]  (url_for)
- `template:templates/quittances_envoyer_mois.html` -> `endpoint:flux.quittances_liste` [template_endpoint]  (url_for)
- `template:templates/quittances_envoyer_mois.html` -> `endpoint:parametres.parametres_smtp` [template_endpoint]  (url_for)
- `template:templates/quittances_liste.html` -> `endpoint:flux.quittance_apercu` [template_endpoint]  (url_for)
- `template:templates/quittances_liste.html` -> `endpoint:flux.quittance_envoyer` [template_endpoint]  (url_for)
- `template:templates/quittances_liste.html` -> `endpoint:flux.quittance_importee_fichier` [template_endpoint]  (url_for)
- `template:templates/quittances_liste.html` -> `endpoint:flux.quittance_importee_form` [template_endpoint]  (url_for)
- `template:templates/quittances_liste.html` -> `endpoint:flux.quittance_importee_supprimer` [template_endpoint]  (url_for)
- `template:templates/quittances_liste.html` -> `endpoint:flux.quittances_envoyer_mois` [template_endpoint]  (url_for)
- `template:templates/quittances_liste.html` -> `endpoint:flux.versement_gestionnaire_nouveau` [template_endpoint]  (url_for)
- `template:templates/rapports.html` -> `endpoint:locatif.rapport_mensuel_pdf` [template_endpoint]  (url_for)
- `template:templates/rapprochement.html` -> `endpoint:depenses.depense_ajouter` [template_endpoint]  (url_for)
- `template:templates/rapprochement.html` -> `endpoint:depenses.depense_modifier` [template_endpoint]  (url_for)
- `template:templates/rapprochement.html` -> `endpoint:flux.flux_liste` [template_endpoint]  (url_for)
- `template:templates/rapprochement.html` -> `endpoint:flux.quittance_apercu` [template_endpoint]  (url_for)
- `template:templates/rapprochement.html` -> `endpoint:rapprochement.rapprochement` [template_endpoint]  (url_for)
- `template:templates/rapprochement.html` -> `endpoint:rapprochement.rapprochement_supprimer` [template_endpoint]  (url_for)
- `template:templates/rapprochement.html` -> `endpoint:rapprochement.rapprochement_upload` [template_endpoint]  (url_for)
- `template:templates/rapprochement_generique.html` -> `endpoint:comptabilite.comptabilite_controle_vue` [template_endpoint]  (url_for)
- `template:templates/rapprochement_generique.html` -> `endpoint:comptabilite.rapprochement_generique_creer` [template_endpoint]  (url_for)
- `template:templates/rapprochement_generique.html` -> `endpoint:comptabilite.rapprochement_generique_proposer` [template_endpoint]  (url_for)
- `template:templates/rapprochement_generique.html` -> `endpoint:comptabilite.rapprochement_generique_supprimer` [template_endpoint]  (url_for)
- `template:templates/recherche.html` -> `endpoint:biens.biens_modifier` [template_endpoint]  (url_for)
- `template:templates/recherche.html` -> `endpoint:dashboard.recherche` [template_endpoint]  (url_for)
- `template:templates/recherche.html` -> `endpoint:documents.documents_modifier` [template_endpoint]  (url_for)
- `template:templates/recherche.html` -> `endpoint:flux.quittance_apercu` [template_endpoint]  (url_for)
- `template:templates/recherche.html` -> `endpoint:locataires.locataires_modifier` [template_endpoint]  (url_for)
- `template:templates/recherche.html` -> `endpoint:travaux.travaux_modifier` [template_endpoint]  (url_for)
- `template:templates/recherche_documents.html` -> `endpoint:documents.documents_apercu_niveau3` [template_endpoint]  (url_for)
- `template:templates/recherche_documents.html` -> `endpoint:documents.documents_telecharger_niveau3` [template_endpoint]  (url_for)
- `template:templates/recherche_documents.html` -> `endpoint:recherche_documents.recherche_documents` [template_endpoint]  (url_for)
- `template:templates/regularisation_form.html` -> `endpoint:locatif.regularisation_liste` [template_endpoint]  (url_for)
- `template:templates/regularisation_guide.html` -> `endpoint:locatif.regularisation_liste` [template_endpoint]  (url_for)
- `template:templates/regularisation_guide.html` -> `endpoint:locatif.regularisation_notice` [template_endpoint]  (url_for)
- `template:templates/regularisation_liste.html` -> `endpoint:locatif.regularisation_ajouter` [template_endpoint]  (url_for)
- `template:templates/regularisation_liste.html` -> `endpoint:locatif.regularisation_decompte_pdf` [template_endpoint]  (url_for)
- `template:templates/regularisation_liste.html` -> `endpoint:locatif.regularisation_guide` [template_endpoint]  (url_for)
- `template:templates/regularisation_liste.html` -> `endpoint:locatif.regularisation_liste` [template_endpoint]  (url_for)
- `template:templates/regularisation_liste.html` -> `endpoint:locatif.regularisation_notice` [template_endpoint]  (url_for)
- `template:templates/regularisation_liste.html` -> `endpoint:locatif.regularisation_supprimer` [template_endpoint]  (url_for)
- `template:templates/regularisation_rapprochement.html` -> `endpoint:locatif.regularisation_liste` [template_endpoint]  (url_for)
- `template:templates/regularisation_rapprochement.html` -> `endpoint:locatif.regularisation_rapprochement_creer` [template_endpoint]  (url_for)
- `template:templates/regularisation_rapprochement.html` -> `endpoint:locatif.regularisation_rapprochement_ignorer` [template_endpoint]  (url_for)
- `template:templates/regularisation_rapprochement.html` -> `endpoint:locatif.regularisation_rapprochement_proposer` [template_endpoint]  (url_for)
- `template:templates/regularisation_rapprochement.html` -> `endpoint:locatif.regularisation_rapprochement_recalculer` [template_endpoint]  (url_for)
- `template:templates/regularisation_rapprochement.html` -> `endpoint:locatif.regularisation_rapprochement_supprimer` [template_endpoint]  (url_for)
- `template:templates/regularisation_rapprochement.html` -> `endpoint:locatif.regularisation_rapprochement_valider` [template_endpoint]  (url_for)
- `template:templates/relance_apercu.html` -> `endpoint:locatif.relance_pdf` [template_endpoint]  (url_for)
- `template:templates/relance_apercu.html` -> `endpoint:locatif.relances_liste` [template_endpoint]  (url_for)
- `template:templates/relances_liste.html` -> `endpoint:locatif.ouvrir_contentieux_route` [template_endpoint]  (url_for)
- `template:templates/relances_liste.html` -> `endpoint:locatif.relance_apercu` [template_endpoint]  (url_for)
- `template:templates/relances_liste.html` -> `endpoint:locatif.relance_email` [template_endpoint]  (url_for)
- `template:templates/relances_liste.html` -> `endpoint:parametres.parametres_smtp` [template_endpoint]  (url_for)
- `template:templates/renouvellement_baux.html` -> `endpoint:locataires.locataires_modifier` [template_endpoint]  (url_for)
- `template:templates/renouvellement_baux.html` -> `endpoint:locatif.renouvellement_appliquer` [template_endpoint]  (url_for)
- `template:templates/renouvellement_baux.html` -> `endpoint:locatif.renouvellement_appliquer_tous` [template_endpoint]  (url_for)
- `template:templates/rentabilite_liste.html` -> `endpoint:biens.biens_modifier` [template_endpoint]  (url_for)
- `template:templates/revision_appliquer_tous.html` -> `endpoint:locatif.revision_liste` [template_endpoint]  (url_for)
- `template:templates/revision_lettre.html` -> `endpoint:locatif.revision_lettre_pdf` [template_endpoint]  (url_for)
- `template:templates/revision_lettre.html` -> `endpoint:locatif.revision_liste` [template_endpoint]  (url_for)
- `template:templates/revision_liste.html` -> `endpoint:juridique.indices_irl` [template_endpoint]  (url_for)
- `template:templates/revision_liste.html` -> `endpoint:locataires.locataires_modifier` [template_endpoint]  (url_for)
- `template:templates/revision_liste.html` -> `endpoint:locatif.revision_appliquer_new` [template_endpoint]  (url_for)
- `template:templates/revision_liste.html` -> `endpoint:locatif.revision_appliquer_tous` [template_endpoint]  (url_for)
- `template:templates/revision_liste.html` -> `endpoint:locatif.revision_lettre_apercu` [template_endpoint]  (url_for)
- `template:templates/revision_liste.html` -> `endpoint:locatif.revision_manuelle` [template_endpoint]  (url_for)
- `template:templates/revision_manuelle.html` -> `endpoint:juridique.indices_irl` [template_endpoint]  (url_for)
- `template:templates/revision_manuelle.html` -> `endpoint:locatif.revision_liste` [template_endpoint]  (url_for)
- `template:templates/saisie_guidee.html` -> `endpoint:parametres.controle_bascule` [template_endpoint]  (url_for)
- `template:templates/sinistres_form.html` -> `endpoint:documents.documents_liste` [template_endpoint]  (url_for)
- `template:templates/sinistres_form.html` -> `endpoint:sinistres.sinistres_liste` [template_endpoint]  (url_for)
- `template:templates/sinistres_liste.html` -> `endpoint:documents.documents_liste` [template_endpoint]  (url_for)
- `template:templates/sinistres_liste.html` -> `endpoint:sinistres.sinistres_ajouter` [template_endpoint]  (url_for)
- `template:templates/sinistres_liste.html` -> `endpoint:sinistres.sinistres_liste` [template_endpoint]  (url_for)
- `template:templates/sinistres_liste.html` -> `endpoint:sinistres.sinistres_modifier` [template_endpoint]  (url_for)
- `template:templates/sinistres_liste.html` -> `endpoint:sinistres.sinistres_supprimer` [template_endpoint]  (url_for)
- `template:templates/societes_form.html` -> `endpoint:societes.societes_associe_enregistrer` [template_endpoint]  (url_for)
- `template:templates/societes_form.html` -> `endpoint:societes.societes_associe_supprimer` [template_endpoint]  (url_for)
- `template:templates/societes_form.html` -> `endpoint:societes.societes_liste` [template_endpoint]  (url_for)
- `template:templates/societes_liste.html` -> `endpoint:comptabilite.vue_entite` [template_endpoint]  (url_for)
- `template:templates/societes_liste.html` -> `endpoint:documents.documents_liste` [template_endpoint]  (url_for)
- `template:templates/societes_liste.html` -> `endpoint:fiscal.fiscal_synthese` [template_endpoint]  (url_for)
- `template:templates/societes_liste.html` -> `endpoint:societes.societes_ajouter` [template_endpoint]  (url_for)
- `template:templates/societes_liste.html` -> `endpoint:societes.societes_modifier` [template_endpoint]  (url_for)
- `template:templates/societes_liste.html` -> `endpoint:societes.societes_supprimer` [template_endpoint]  (url_for)
- `template:templates/syndic_detail.html` -> `endpoint:biens.biens_modifier` [template_endpoint]  (url_for)
- `template:templates/syndic_detail.html` -> `endpoint:locataires.locataires_modifier` [template_endpoint]  (url_for)
- `template:templates/syndic_detail.html` -> `endpoint:syndics.biens_syndics_delier` [template_endpoint]  (url_for)
- `template:templates/syndic_detail.html` -> `endpoint:syndics.syndics_liste` [template_endpoint]  (url_for)
- `template:templates/syndic_detail.html` -> `endpoint:syndics.syndics_modifier` [template_endpoint]  (url_for)
- `template:templates/syndic_detail.html` -> `endpoint:syndics.syndics_supprimer` [template_endpoint]  (url_for)
- `template:templates/syndics_form.html` -> `endpoint:syndics.syndic_detail` [template_endpoint]  (url_for)
- `template:templates/syndics_form.html` -> `endpoint:syndics.syndics_liste` [template_endpoint]  (url_for)
- `template:templates/syndics_liste.html` -> `endpoint:syndics.syndic_detail` [template_endpoint]  (url_for)
- `template:templates/syndics_liste.html` -> `endpoint:syndics.syndics_ajouter` [template_endpoint]  (url_for)
- `template:templates/syndics_liste.html` -> `endpoint:syndics.syndics_liste` [template_endpoint]  (url_for)
- `template:templates/syndics_liste.html` -> `endpoint:syndics.syndics_modifier` [template_endpoint]  (url_for)
- `template:templates/syndics_liste.html` -> `endpoint:syndics.syndics_supprimer` [template_endpoint]  (url_for)
- `template:templates/texte_juridique_detail.html` -> `endpoint:juridique.textes_juridiques_liste` [template_endpoint]  (url_for)
- `template:templates/texte_juridique_form.html` -> `endpoint:juridique.textes_juridiques_liste` [template_endpoint]  (url_for)
- `template:templates/textes_juridiques_liste.html` -> `endpoint:juridique.texte_juridique_abroger` [template_endpoint]  (url_for)
- `template:templates/textes_juridiques_liste.html` -> `endpoint:juridique.texte_juridique_ajouter` [template_endpoint]  (url_for)
- `template:templates/textes_juridiques_liste.html` -> `endpoint:juridique.texte_juridique_consulter_api` [template_endpoint]  (url_for)
- `template:templates/textes_juridiques_liste.html` -> `endpoint:juridique.texte_juridique_marquer_traite` [template_endpoint]  (url_for)
- `template:templates/textes_juridiques_liste.html` -> `endpoint:juridique.texte_juridique_marquer_verifie_mensuel` [template_endpoint]  (url_for)
- `template:templates/textes_juridiques_liste.html` -> `endpoint:juridique.texte_juridique_modifier` [template_endpoint]  (url_for)
- `template:templates/textes_juridiques_liste.html` -> `endpoint:juridique.texte_juridique_supprimer` [template_endpoint]  (url_for)
- `template:templates/textes_juridiques_liste.html` -> `endpoint:juridique.textes_juridiques_initialiser` [template_endpoint]  (url_for)
- `template:templates/textes_juridiques_liste.html` -> `endpoint:juridique.textes_juridiques_liste` [template_endpoint]  (url_for)
- `template:templates/textes_juridiques_liste.html` -> `endpoint:juridique.textes_juridiques_verifier` [template_endpoint]  (url_for)
- `template:templates/textes_juridiques_liste.html` -> `endpoint:parametres.parametres_api_legifrance` [template_endpoint]  (url_for)
- `template:templates/travaux_form.html` -> `endpoint:documents.documents_liste` [template_endpoint]  (url_for)
- `template:templates/travaux_form.html` -> `endpoint:travaux.travaux_liste` [template_endpoint]  (url_for)
- `template:templates/travaux_liste.html` -> `endpoint:documents.documents_liste` [template_endpoint]  (url_for)
- `template:templates/travaux_liste.html` -> `endpoint:travaux.travaux_ajouter` [template_endpoint]  (url_for)
- `template:templates/travaux_liste.html` -> `endpoint:travaux.travaux_liste` [template_endpoint]  (url_for)
- `template:templates/travaux_liste.html` -> `endpoint:travaux.travaux_modifier` [template_endpoint]  (url_for)
- `template:templates/travaux_liste.html` -> `endpoint:travaux.travaux_supprimer` [template_endpoint]  (url_for)
- `template:templates/verifier_document.html` -> `endpoint:dashboard.index` [template_endpoint]  (url_for)
- `template:templates/versement_gestionnaire_form.html` -> `endpoint:flux.quittances_liste` [template_endpoint]  (url_for)
- `template:templates/versement_gestionnaire_form.html` -> `endpoint:gestionnaires.gestionnaire_ajouter` [template_endpoint]  (url_for)
