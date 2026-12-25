---
id: "PLAN-RECETTE-TRANSVERSE"
type: "plan_test"
statut: "LIVRE"
date_creation: "2026-09-12"
date_maj: "2026-09-20"
---
# Recette transversale — scénario courant et attentes

Historique : plan préparé le 12 septembre sous PROMPT_REPRISE_CORRECTIONS version 2 ; version courante actualisée le 20 septembre selon PROMPT_SUITE_G5.md. RAF-16 est implémenté et RAF-12 reçu (consultation neutre, initialisation volontaire). Les opérateurs et résultats effectifs sont ceux des rapports de chaque gel ; ce plan ne constitue pas un verdict de test. Aucun PASS ancien n'est attribué à une nouvelle version sans exécution ou attestation d'identité explicite.

## Porte préalable obligatoire

- Signal explicite du chef attestant le gel final, chemin candidat, HEAD et manifeste des fichiers effectivement livrés (incluant modifications locales pertinentes).
- Sauvegarde/restauration complète RAF07 livrée et interface stabilisée. RAF-16 et RAF-12 réalisés selon les choix reçus ; réception humaine et intégration restent distinctes.
- Copie neuve de ressources publiques uniquement via le socle livré `isolation_transverse.py`, vérifiée contre le manifeste final, dans Tests/Sandboxes/Corrections_Exploitabilite_2026-09-12/qa_transversale/run_NNN.
- Empreinte binaire réelle avant/après par lanceur sans import applicatif ; aucune ouverture SQLite ni copie du réel. Gardes SQLite/fichiers/logs/sauvegardes/SMTP/réseau/moteurs éprouvées avant import applicatif. Clé fictive, TESTING=False, CSRF actif et aucun contournement authentification.
- Bibliothèques et ressources attestées ; horloge réelle, sauf collision de sauvegarde explicitement fixée et remise en état. Aucun moteur ni appel réseau. L'opérateur navigateur reste qa_navigateur ; testclient signifie HTTP côté serveur seulement.

## Parcours cohérent prévu

| Étape | Données/actions | Attente indépendante et preuves |
|---|---|---|
| T01 Entrée | Deux SCI fictives A/B, chacune avec bien et locataire ; A à 780 EUR HC/100 EUR charges, B à 800/100 ; DG 800 ; terme 2028-12-31. Import PDF bail signé fictif et attestation MRH datée. | Relations correctes, original SHA256 récupérable, assurance portée au locataire, aucun croisement A/B. Conservation du bail initial après révision. |
| T02 Loyers/paiements | A : juin 880, deux paiements intentionnels de 440 le même jour, dont premier rejoué après réponse perdue. B : juillet/août 900 chacun impayés. | A juin payé 88000 centimes, exactement deux détails 44000 ; B dette180000. Rejeu premier après fermeture/réouverture : inchangé. Refus montant négatif. |
| T03 Pièces/banque | Deux justificatifs PDF portant exactement le même nom et des contenus distincts. Débit bancaire fictif6327 → dépense63,27 non récupérable. RAF-16 : association native explicite de la pièce classée via la route réelle. | Deux SHA initiaux conservés et téléchargés séparément. Dépense6327 entier, lien bancaire symétrique, témoin B inchangé. Panne à l'archivage : aucun état métier partiel, puis reprise cohérente. Pièce conservée après archive. Relation `id_document_principal` persistante ; téléchargement depuis la dépense avec SHA256 attendu. |
| T04 Révision | A DPE C : 78000 →80000 centimes, indices indépendants156→160 ; seconde soumission ; B DPE F : hausse refusée malgré champs client trompeurs. | A un seul historique 78000→80000 ; B80000 sans nouvel historique ; documents signés originaux inchangés. Une panne injectée à l'écriture réelle est suivie d'une reprise unique. |
| T05 Régularisation | Régularisation2026 de A : provisions appelées200 EUR (juin/août), dépenses récupérables200 EUR, solde nul, date envoi31 janvier. | Création/rejeu sans effet croisé ; échéance fin février par mois civil, affichage/document concordants. Variantes bornées date/année invalide sans écriture métier. |
| T06 Sortie | A août900 payé600 ; sortie31/08/2026, dette300, DG800, dégâts finaux validés75. B dette1800, DG800, dégâts0. Exception EDL fictive explicitement motivée si utilisée. | A net42500 ; B dette résiduelle100000, jamais Compte soldé. Ancien terme conservé, vraie date sortie dans occupation et documents. Créances existantes conservées, rejeu restitution sans doublon. |
| T07 Export | Export complet et par entité ; SCI isolée fictive supplémentaire de contrôle sans bien. | Entités isolées présentes, relations nécessaires présentes, A filtrée sans données B. Montants export/base/HTML/PDF concordants. Aucune promesse de réimport universel. |
| T08 Sauvegarde | Trois états fictifs0/1/2 dans la même seconde, sauvegarde complète finale avec pièces et configuration nécessaire. | Trois états récupérables ; base/pièces du même instantané ; original signé et deux homonymes SHA inchangés. |
| T09 Restauration | Restaurer dans un autre sous-dossier vide, démarrer une nouvelle instance gardée, relire intégralité données/pièces/liens/export. | Relation dépense/pièce native conservée, SHA256 exact et chemin sous la racine restaurée sans référence vers l’ancien dossier ; résultats A42500/B-100000 ; intention paiement/restitution conservée au rejeu. Archive manquante/corrompue refusée ; cible préexistante intacte après panne restauration. |

Les montants de révision sont calculés en amont (78000×160/156=80000), et les soldes sont des attentes fixes indépendantes (80000−30000−7500=42500 ;180000−80000=100000), jamais recalculés par le helper testé pour fabriquer l'attendu.

## Exécution et limites

Runner livré en phases distinctes création → réouverture → restauration → réouverture restaurée, sur la même chaîne de données fictives. Les pannes restent isolées et relevées comme événements attendus ; les erreurs de harnais restent visibles et requièrent un nouveau run conservé. Aucun test retiré pour PASS. Vérification de manifeste à chaque phase ; delta après gel signifie contrôles affectés à rejouer.

Les scénarios ciblés de concurrence paiement, migrations historiques/interruption/reprise, amortissements et variantes fiscales restent des non-régressions complémentaires exécutées sur la même version finale : leur présence ne remplace pas la chaîne ci-dessus. Les montants fiscaux IR1080/LMNP1000/IS1000-impôt150 restent bornés aux hypothèses documentées.

Les documents PDF sont produits/extraits par le scénario ; cela ne prouve pas leur rendu visuel. Navigateur réel : succès/refus, retour/rechargement/annulation/saisie conservée relèvent de l’opérateur navigateur désigné par le chef et de preuves distinctes. Aucun certificat d'accessibilité, de conformité fiscale globale, de réception humaine, de diffusion ou d'exploitation du réel.

Preuves historiques conservées sous `Tests/Preuves/Corrections_Exploitabilite_2026-09-12/qa_transversale/` ; campagne de suite sous `suite_g5_2026-09-20/qa/`. Voir le rapport correspondant au gel effectivement testé. La notice `README_RUNNER.md` donne les commandes et gardes du scénario livré. RAF-12 est couvert par le worker indépendant et les suites complémentaires, pas inventé comme étape de cette chaîne. Les exports de consultation ne contiennent pas les dépenses individuelles/pièces ; la conservation complète est testée par sauvegarde/restauration.
