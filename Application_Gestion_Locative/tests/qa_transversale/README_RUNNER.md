---
id: "NOTICE-RUNNER-TRANSVERSE"
type: "notice"
statut: "LIVRE"
date_creation: "2026-09-12"
date_maj: "2026-09-20"
---
# Exécuter la recette transversale livrée

La présente notice décrit le scénario courant. La version initiale du 12 septembre était une préparation sans essai lancé et réservait RAF-12/16 ; cette situation est historique. RAF-16 est maintenant implémenté (pièce classée facultative) et RAF-12 suit le choix reçu le 20 septembre (consultation neutre, initialisation volontaire). Les rapports et journaux identifient chaque version effectivement exécutée ; aucun succès ancien ne vaut preuve d'une version ultérieure.

## Gel et racines

Le modèle `freeze_contract.template.json` n'autorise aucune exécution. Utiliser le contrat publié par le chef pour la version courante : `status: FINAL_FROZEN`, propriétaire `/root`, autorisation, HEAD et manifeste complet des fichiers livrés. Une édition du candidat après ce gel fait échouer le lanceur. Le gel documentaire suivant peut attester l'identité des sources et tests avec la version déjà testée, mais cette identité doit être vérifiée et documentée.

Depuis la racine du workspace principal, configurer le workspace autoritatif et le chemin du contrat fourni par le chef. Ne pas prendre le candidat comme workspace autoritatif. Le runtime ci-dessous possède les dépendances Flask/reportlab/pypdf/openpyxl. Choisir un nom de run jamais utilisé ; conserver le même nom pour les quatre phases.

```powershell
$env:EXP_QA_WORKSPACE=(Get-Location).Path
$qaSource='Tests/Sandboxes/Corrections_Exploitabilite_2026-09-12/candidat/Application_Gestion_Locative'
$qaFreeze='Optimisation_IA/Corrections_Exploitabilite_2026-09-12/Gel_Candidat_G8.json' # contrat courant fourni par le chef ; adapter si autre version
$qaRun='run_transverse_nouveau_01' # choisir un nom encore inexistant
& 'Application_Gestion_Locative/.venv/Scripts/python.exe' -B "$qaSource/tests/qa_transversale/run_final.py" --freeze $qaFreeze --run $qaRun --phase initial
# Continuer seulement si chaque commande précédente a retourné 0.
& 'Application_Gestion_Locative/.venv/Scripts/python.exe' -B "$qaSource/tests/qa_transversale/run_final.py" --freeze $qaFreeze --run $qaRun --phase reopen
& 'Application_Gestion_Locative/.venv/Scripts/python.exe' -B "$qaSource/tests/qa_transversale/run_final.py" --freeze $qaFreeze --run $qaRun --phase restore
& 'Application_Gestion_Locative/.venv/Scripts/python.exe' -B "$qaSource/tests/qa_transversale/run_final.py" --freeze $qaFreeze --run $qaRun --phase restored
```

Le contrat indiqué doit déjà exister et correspondre exactement au candidat ; ne pas créer soi-même un faux gel pour passer le contrôle. Chaque phase démarre un nouveau processus. Le run se trouve sous `Tests/Sandboxes/Corrections_Exploitabilite_2026-09-12/qa_transversale/` et les journaux/intégrités sous `Tests/Preuves/Corrections_Exploitabilite_2026-09-12/qa_transversale/`. Le lanceur refuse de remplacer une preuve de phase. Il n'importe pas l'application et calcule uniquement les empreintes binaires du réel, avant et après. Ne pas ouvrir SQLite ni copier la base réelle.

## Ce que le scénario vérifie

`scenario.py` prépare une copie neuve des seules ressources publiques, contrôle son manifeste, puis éprouve les gardes SQLite, fichiers/logs/sauvegardes, secrets, réseau, SMTP, sous-processus et moteurs avant l'import applicatif. TESTING est faux et CSRF actif. L'exception de configuration n'autorise que les `.env/.secret_key` entièrement fictifs du nouveau sandbox ; une sonde supplémentaire maintient le refus du secret extérieur. Aucune validation ni calcul métier n'est remplacé.

Le scénario conserve les paiements uniques, pièces homonymes, révisions atomiques, montants de sortie attendus et journal récupérable. RAF-16 passe par la route réelle pour associer la pièce à la dépense, préserve référence manuelle/montant/banque et télécharge exactement le fichier attendu. Relecture et restauration vérifient relation native, SHA256 identique et fichier sous la racine restaurée, sans référence vers l'ancien dossier. La restauration emploie `db.recovery_bundle` puis importe exclusivement l'application restaurée, dont les hashes de code sont vérifiés.

Les données métier sont entièrement fictives ; les quelques injections SQL de fixture (notamment DG800, banque et triggers de panne) sont visibles dans le scénario. Créations et opérations métier examinées utilisent les routes réelles. Les erreurs de harnais et résultats FAIL restent conservés ; un nouveau run est nécessaire après correction.

## Compléments et limites

RAF-12 est vérifié par `worker_raf12_16_independent.py` et les tests dédiés : GET neutre, action volontaire, atomicité, conservation des lignes personnalisées et rejeu. Les instructions indépendantes sont dans `../README_RAF16.md`. Les suites historiques de `worker_affected_suites.py` utilisent TESTING vrai et CSRF désactivé dans leurs fixtures : elles ne certifient pas la protection CSRF.

La chaîne transversale utilise testclient, pas un navigateur réel. Rendu visuel PDF, clavier, focus, zoom, petite fenêtre, dialogues et état vivant après POST nécessitent leurs preuves séparées ; une limite d'outil ne vaut pas PASS. Export de consultation Excel/CSV : pas de dépenses individuelles avec leurs pièces ; la sauvegarde complète conserve cette relation. Aucune réception humaine, intégration au principal, exploitation du réel ou conformité générale n'est déduite des tests.

Livraison : `scenario.py`, `run_final.py`, `isolation_transverse.py`, `Plan_Recette.md`, cette notice, `freeze_contract.template.json`, `worker_raf12_16_independent.py` et `worker_affected_suites.py`. Les preuves de campagne restent dans le chantier externe, sans réécriture des historiques.
