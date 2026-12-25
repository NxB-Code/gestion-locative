# Démo du logiciel (données fictives)

1. **À quoi ça sert** : juger le visuel du logiciel sur un jeu réaliste (5 entités, 16 biens, loyers de janvier 2025 à aujourd'hui, impayés, révisions, travaux, banque…), sans aucun risque pour votre vraie base.
2. **Lancer** : double-clic sur `Demo\Lancer_Demo.bat`. Il prépare le dossier `Projets\Gestion locative DEMO\`, y extrait le code de `master`, génère la base fictive, lance le logiciel sur le **port 5050** et ouvre le navigateur.
3. **Reconnaître la démo** : bandeau orange « DÉMONSTRATION — données fictives » en haut de chaque page. Le vrai logiciel reste sur le port 5000.
4. **Arrêter** : fermez la fenêtre noire du lanceur (ou Ctrl+C dedans).
5. **Relancer** : le dossier DEMO est refait à neuf à chaque lancement (la base repart des mêmes données, mises à jour au jour du lancement).
6. **Garanties** : le lanceur n'écrit que dans le dossier DEMO ; il ne touche ni au dépôt, ni à la vraie base, ni à `Sauvegardes gestion locative`. Les sauvegardes de la démo restent dans le dossier DEMO. Aucune IA n'est lancée.
7. **Refus automatiques** : le générateur refuse la base réelle ; le lanceur refuse de démarrer si le port 5050 est déjà pris.
8. **Options** : `--sans-navigateur` (n'ouvre pas le navigateur), `--preparer-seulement` (prépare sans lancer).
9. **Tout est inventé** : noms, adresses, montants. Aucun lien avec des personnes ou biens réels.
10. **Limite connue** : l'historique 2025 est posé tel quel dans la base, alors que le logiciel réel démarre au 01/01/2026 (DEC-020) : c'est voulu pour la démo.
