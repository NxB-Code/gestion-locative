---
id: "NOTICE-RAF16-G6"
type: "notice"
statut: "LIVRE"
date_creation: "2026-09-20"
date_maj: "2026-09-20"
---
# Reproduire les contrôles développeur RAF-16

Lancer depuis la racine du workspace principal, jamais depuis une base d'exploitation. Le script copie uniquement les sources publiques du candidat dans un **run neuf** ; il éprouve les gardes avant import, crée des données entièrement fictives et conserve manifeste/imports/résultats JSON dans ce run. Aucun document privé ni moteur requis. CSRF actif, TESTING faux. Le script refuse un run initial existant.

```powershell
$env:EXP_QA_WORKSPACE=(Get-Location).Path
$raf16source='Tests/Sandboxes/Corrections_Exploitabilite_2026-09-12/candidat/Application_Gestion_Locative'
$raf16run='Tests/Sandboxes/Corrections_Exploitabilite_2026-09-12/suite_g5_2026-09-20/code/run_NOUVEAU'
& 'Application_Gestion_Locative/.venv/Scripts/python.exe' -B "$raf16source/../Verifications/autonomes_2026-09/verifier_raf16_piece_principale.py" --source $raf16source --guards "$raf16source/tests/qa_transversale" --root $raf16run --phase initial
& 'Application_Gestion_Locative/.venv/Scripts/python.exe' -B "$raf16source/../Verifications/autonomes_2026-09/verifier_raf16_piece_principale.py" --source $raf16source --guards "$raf16source/tests/qa_transversale" --root $raf16run --phase reopen
& 'Application_Gestion_Locative/.venv/Scripts/python.exe' -B "$raf16source/../Verifications/autonomes_2026-09/verifier_raf16_piece_principale.py" --source $raf16source --guards "$raf16source/tests/qa_transversale" --root $raf16run --phase restored
```

Attendus : 14 groupes initiaux, 1 relecture, 1 relecture restaurée ; code 0 à chaque phase. Les phases de relecture importent la copie déjà préparée, non le candidat courant. Garder chaque FAIL/erreur de harnais ; ne jamais effacer un run pour relancer.

Les catégories de compatibilité suivent le modèle existant : N-N bien et locataire puis bien effectif, héritages bien/assurance/régularisation/locataire, société. Un classement société sans biens précis couvre ses biens ; avec des biens explicites, la compatibilité est limitée à ceux-ci. Pièce partagée autorisée pour chacune de ses cibles compatibles. Le sélecteur expose les identifiants et périmètres ; la validation serveur fait autorité.

Une valeur vide demande volontairement le retrait ; un champ omis conserve le lien. Une ancienne archive peut rester liée ; une nouvelle association vers une archive est refusée. Une pièce absente/inaccessible reste identifiable, sans téléchargement d'une homonyme.

L'export Excel/CSV existant reste un export de consultation, sans les dépenses individuelles et leur pièce. La sauvegarde complète inclut la base et les pièces, avec restauration relocalisée vérifiée. Les tests testclient ne prouvent ni clavier, ni zoom, ni comportement vivant du navigateur.

## Tests indépendants consolidés après G6

Le candidat livre `qa_transversale/worker_raf12_16_independent.py` avec les corrections de harnais éprouvées au run indépendant G6-03 : fixture avec surface positive et oracle du plan personnalisé distinguant consultation neutre, complément annoncé créé au POST sans modifier la ligne existante, puis rejeu stable. Les essais antérieurs restent dans les preuves G6. Les gardes précèdent toujours les imports ; CSRF reste actif dans ce worker.

Le test historique `test_navigation_unifiee_creations_documents.py` contrôle désormais la consultation neutre RAF-12, l'absence de plan et de journal au GET, leur création uniquement après le POST volontaire, puis la conservation du plan au GET/rejeu après changement du prix d'achat. Shell, navigation, impression et tableau après création restent contrôlés. Son exécution par `worker_affected_suites.py` utilise les fixtures pytest historiques (TESTING vrai, CSRF désactivé) : elle ne certifie pas la protection CSRF.

Ces fichiers sont consolidés à partir de G7. Chaque exécution doit citer son gel exact ; les succès G6 restent des preuves G6. Une mise à jour documentaire ultérieure ne permet de conserver la portée des preuves G7 qu'après attestation de l'identité des sources et tests par le chef.

## Exécuter la QA indépendante livrée

Depuis le workspace principal, utiliser le contrôleur externe de la campagne, qui vérifie le gel avant/après, ouvre seulement le réel en lecture binaire pour son hash et conserve journaux/codes/intégrités. Passer explicitement le worker livré pour éviter de reprendre la première version historique du harnais. Un run neuf est obligatoire ; après un échec initial, ne pas poursuivre en phase reopen.

```powershell
$env:EXP_QA_WORKSPACE=(Get-Location).Path
$qaSource='Tests/Sandboxes/Corrections_Exploitabilite_2026-09-12/candidat/Application_Gestion_Locative'
$qaFreeze='Optimisation_IA/Corrections_Exploitabilite_2026-09-12/Gel_Candidat_G8.json' # contrat courant fourni par le chef ; adapter si autre version
$qaControl='Tests/Preuves/Corrections_Exploitabilite_2026-09-12/suite_g5_2026-09-20/qa/control_final.py'
$qaRun='run_independent_nouveau_01' # nom jamais utilisé
& 'Application_Gestion_Locative/.venv/Scripts/python.exe' -B $qaControl --freeze $qaFreeze --job independent --worker "$qaSource/tests/qa_transversale/worker_raf12_16_independent.py" --run $qaRun --phase initial
# Continuer uniquement après un code 0.
& 'Application_Gestion_Locative/.venv/Scripts/python.exe' -B $qaControl --freeze $qaFreeze --job independent --worker "$qaSource/tests/qa_transversale/worker_raf12_16_independent.py" --run $qaRun --phase reopen
```

Le contrat doit exister et correspondre au candidat courant. Le contrôleur prépare `QA_SOURCE`, `QA_RUN`, `QA_PHASE`, `QA_FREEZE` et `QA_HARNESS` pour le worker ; aucun lancement direct sans ces gardes. Les runs et preuves sont sous les racines sandbox/preuves `suite_g5_2026-09-20/qa/`. Attendus du worker consolidé : 30 contrôles initiaux et 4 à la réouverture, codes 0 ; toute différence doit être lue dans les résultats bruts, jamais effacée.

Pour les suites historiques affectées, choisir un autre run neuf et lancer le même contrôleur avec `--job pytest --worker "$qaSource/tests/qa_transversale/worker_affected_suites.py" --phase initial`. Ce worker dépend aussi des bibliothèques publiques historiques autorisées par son harnais. Il déclare les limites TESTING/CSRF de ses fixtures. La chaîne complète sauvegarde/restauration a ses quatre commandes dans `qa_transversale/README_RUNNER.md`.
