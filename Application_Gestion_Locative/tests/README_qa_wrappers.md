# Exécuter les vérifications autonomes livrées

Ces scripts autonomes s'exécutent directement avec Python ; leur absence de collecte pytest ne vaut ni réussite ni couverture pytest. Le workspace autoritatif doit être fourni explicitement avant de charger un wrapper. Le répertoire candidat ne doit pas être utilisé comme workspace autoritatif.

Depuis le workspace principal :

```powershell
$env:EXP_QA_WORKSPACE=(Get-Location).Path
$app=Join-Path $env:EXP_QA_WORKSPACE 'Tests/Sandboxes/Corrections_Exploitabilite_2026-09-12/candidat/Application_Gestion_Locative'
$runs=Join-Path $env:EXP_QA_WORKSPACE 'Tests/Sandboxes/Corrections_Exploitabilite_2026-09-12'
$python=Join-Path $env:EXP_QA_WORKSPACE 'Application_Gestion_Locative/.venv/Scripts/python.exe'

& $python "$app/tests/verify_packaging_qa_wrappers.py" --wrapper recovery --source $app --root "$runs/packaging_qa_wrappers/recovery_NEUF"
& $python "$app/tests/verify_packaging_qa_wrappers.py" --wrapper exploitation --source $app --root "$runs/packaging_qa_wrappers/exploitation_NEUF"
& $python "$app/tests/verify_packaging_qa_wrappers.py" --wrapper ui --source $app --root "$runs/packaging_qa_wrappers/ui_NEUF"
& $python "$app/tests/verify_packaging_qa_wrappers.py" --wrapper sortie --source $app --root "$runs/packaging_qa_wrappers/sortie_NEUF"
```

Chaque root doit être réellement neuf : remplacer NEUF à chaque campagne. Le smoke appelle les vrais prepare/install_guards, vérifie leurs sondes, prépare une base fictive, importe ensuite l'application copiée et teste un GET avec CSRF actif et TESTING False. Il contrôle aussi que la seule exception de configuration recovery reste confinée aux fichiers fictifs du root. Cela qualifie le packaging, pas l'acceptation métier ni la recette finale.

Les quatre wrappers appliquent le même prepare canonique : source explicite obligatoire (principal baseline ou candidat identifié par préflight), root neuf strictement dans le chantier, refus des symlinks/jonctions et parité des empreintes avant/après copie. Aucun répertoire n'est créé si la racine ou la source est refusée. Le smoke éprouve aussi une source omise et un sous-dossier source non autorisé. Les douze sondes incluent les URI SQLite et UDP ; l'exception de configuration fictive recovery demeure locale.

Commandes des campagnes métier associées, également avec des roots neufs :

```powershell
& $python "$app/../Verifications/autonomes_2026-09/verifier_recovery_bundle_20260912.py" --source $app --root "$runs/recovery_packaging_NEUF"
& $python "$app/../Verifications/autonomes_2026-09/verifier_corrections_exploitation_20260912.py" --source $app --root "$runs/exploitation_packaging_NEUF"
& $python "$app/../Verifications/autonomes_2026-09/verifier_exploitabilite_ui_banque_rapport.py" --source $app --root "$runs/ui_packaging_NEUF"
& $python "$app/Verifications/verify_correction_exp_sortie.py" --source $app --root "$runs/sortie_packaging_NEUF"
```

La phase recovery --boot est une reprise du même run fictif terminé, dans un nouveau processus ; elle ne prépare aucune nouvelle source. Respecter le protocole du test de restauration. Ne pas changer les gardes pour simuler une réussite. Les dépendances Python publiques du projet doivent être disponibles ; aucune donnée privée, SMTP, IA ou appel réseau applicatif n'est autorisé.

Les six fichiers de qa_transversale accompagnent la livraison. Lire son README_RUNNER.md : le modèle de contrat n'est pas une autorisation de recette. Aucune phase transversale ne peut être exécutée avant le gel explicite et complet du chef.
