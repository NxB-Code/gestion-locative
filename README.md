# Gestion locative

Logiciel local de gestion locative et de comptabilité pour un bailleur (personne physique, SCI à l'IR ou à l'IS, LMNP).
Application web locale : Python, Flask, SQLite. Les données restent sur le poste : le logiciel ne transmet aucune
donnée de gestion à un tiers sans action de son utilisateur (par exemple l'envoi d'un courriel qu'il déclenche
lui-même, ou un rappel qu'il a programmé). La veille juridique interroge l'API officielle Légifrance sur des textes de loi, si l'utilisateur y a
configuré son accès ; l'analyse des pièces par IA tourne en local (Ollama, sur le poste).

> État au 14 décembre 2026 : version 1.0 en préparation, prévue fin décembre 2026. Ce dépôt ne contient
> **aucune donnée réelle** : les noms, adresses et numéros visibles dans le code et les tests sont fictifs.

## Ce que fait le logiciel

| Domaine | Exemples |
|---|---|
| Biens et baux | biens, lots, locataires, baux, révision du loyer (IRL, ILC, ILAT), dépôt de garantie |
| Loyers | avis d'échéance, quittances, encaissements, relances, régularisation des charges |
| Comptabilité | selon le régime : recettes-dépenses (IR), partie double (IS), comptabilité simplifiée (LMNP) |
| Déclarations | aides au remplissage (2072, 2044, 2031/2033, 2065), échéances fiscales |
| Documents | pièces jointes, PDF générés, contrôles de cohérence |

## Installer et lancer (Windows)

1. Installer [uv](https://docs.astral.sh/uv/) ; Python 3.14.3 est installé par uv.
2. Dans `Application_Gestion_Locative` : `uv sync`.
3. Lancer : `lancer.bat`, puis ouvrir l'adresse affichée dans le navigateur.

Un jeu de données **fictif** se génère avec `Demo/generer_jeu_demo.py`.

## Tests

Dans `Application_Gestion_Locative` : `uv run python -m pytest tests -q`.
Sur GitHub, le workflow « Tests » lance la suite en tâches parallèles (Linux, plus une tâche Windows).

## Protection des données

- Les données du bailleur (base, pièces, sauvegardes) ne sont jamais dans ce dépôt (`.gitignore` strict).
- Chaque envoi passe d'abord par un scanner de fuites (`outils_depot/scanner_fuites.py`) : IBAN, SIRET, téléphones,
  courriels, adresses, chemins de poste, secrets. Le moindre constat bloque l'envoi.

## Signaler une faille

Ne publiez pas de faille de sécurité dans un message public : voir `SECURITY.md`.

## Licence

GNU Affero General Public License v3.0 (AGPL-3.0) : voir `LICENSE`.
Vous pouvez utiliser, étudier, modifier et redistribuer ce logiciel. Toute version modifiée, même proposée seulement
en ligne, doit être publiée sous la même licence, avec son code source.
