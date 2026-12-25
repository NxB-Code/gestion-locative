# Environnement du projet — Gestion Locative

Ce document explique comment installer, lancer et maintenir l'environnement Python du projet.

## Demarrage sans IA et reprise apres arret

Pendant la pause Gemini/OCR, ouvrir un terminal dans le dossier de l'application
et lancer `lancer.bat --hors-ia`. Dans PowerShell utiliser `./lancer.bat --hors-ia`.
Ce mode empeche les deux demarrages automatiques de moteur et le bootstrap de
telechargement, meme si l'option IA avait ete activee auparavant. Les options
enregistrees restent disponibles et inchangees. Ne pas ouvrir les commandes
manuelles IA/OCR pendant cette pause : ce mode de demarrage ne constitue pas
une interdiction generale des actions manuelles dans les ecrans IA.

1. Sur un poste neuf, installer les prerequis indiques ci-dessous, puis ouvrir
   `installer.bat`. Attendre le message « INSTALLATION TERMINEE ». L'installation
   des dependances Python necessite Internet ; aucun modele IA n'est installe.
2. Lancer `lancer.bat --hors-ia`. Garder sa fenetre ouverte. Le navigateur
   s'ouvre tout seul quand le logiciel est pret.
3. Pour arreter, revenir dans la fenetre puis presser Ctrl+C. Pour reprendre,
   relancer la meme commande. Ne pas relancer l'installation a chaque usage.
4. Si « L'installation n'est pas terminee » apparait, reprendre `installer.bat`.
   Si le port 5000 est occupe, verifier si une autre fenetre de cette application
   est deja ouverte. Ne pas terminer un processus inconnu.
5. Apres une panne, verifier le dernier enregistrement dans l'ecran concerne
   avant de le soumettre a nouveau. Avant une restauration, conserver l'etat
   actuel et suivre l'ecran Sauvegardes. Une restauration de base seule ne
   restitue pas les fichiers des pieces ni la configuration locale. Pour un
   autre poste ou dossier, utiliser la section « Recuperation complete ».

### Recuperation complete dans un nouveau dossier

Dans Sauvegardes, fermer les autres instances du logiciel et les pieces
ouvertes, puis creer l'ensemble complet. Garder ce ZIP prive sur un support
distinct : il contient base, pieces (y compris celles referencees hors du
dossier habituel) et configuration necessaire. Une piece absente ou modifiee
pendant la copie fait refuser l'ensemble, sans remplacer les anciens fichiers.

Pour reprendre apres perte de poste, reinstaller la meme version du logiciel,
ouvrir Sauvegardes puis choisir le ZIP et un nouveau dossier qui n'existe pas
encore. Pour les ZIP de plus de 16 Mio, utiliser le champ chemin local dans
cet ecran. La verification precede toute publication du nouveau dossier ;
la base et les pieces actuelles restent conservees. Apres succes, fermer
l'ancienne application et suivre REPRENDRE.txt dans le dossier restaure :
installer.bat puis lancer.bat. Verifier entites, montants et pieces.
Les chemins des pieces et la destination des sauvegardes sont adaptes au
nouveau dossier. Aucun ancien dossier n'est ecrase et aucun moteur IA n'est
lance par la restauration.

Alternative sans ouverture automatique du navigateur, dans PowerShell :

```powershell
$env:GESTION_LOCATIVE_HORS_IA = '1'
./.venv/Scripts/python.exe app.py
```

Sans cette variable, le demarrage respecte le parametre IA enregistre : une IA
desactivee ne lance plus non plus de bootstrap. Ne pas activer une IA pour
verifier le fonctionnement locatif. La recette technique sur donnees fictives
ne remplace pas une prise en main par un utilisateur novice.

## Prerequis

- **Windows 10 ou 11**
- **Python 3.14.3** exactement, installe et accessible dans le PATH
- **uv** (gestionnaire de paquets et d'environnements Python)

### Installer uv

Si `uv` n'est pas encore installe, ouvrez PowerShell et executez :

```powershell
powershell -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex"
```

Fermez puis rouvrez votre terminal pour que le PATH soit mis a jour.

Verification :

```
uv --version
```

## Installation de l'environnement

Double-cliquez sur **`installer.bat`** ou executez dans un terminal :

```
installer.bat
```

Ce script :
1. Verifie que `uv` est installe
2. Cree un environnement virtuel local dans `.venv\`
3. Installe toutes les dependances depuis `pyproject.toml` et `uv.lock`
4. Imposera un echec si `uv.lock` n'est pas respecte

## Lancer l'application

Double-cliquez sur **`lancer.bat`** ou executez :

```
lancer.bat
```

L'application doit etre exploitee en local uniquement. Le choix par defaut est
un service Flask lie a la boucle locale `127.0.0.1:5000` ; si le navigateur
ouvre `http://localhost:5000`, il s'agit du meme poste via l'alias loopback.

Regle d'exploitation :

- conserver `127.0.0.1` comme hote par defaut ;
- ne pas exposer Flask sur `0.0.0.0` ou sur une IP reseau sans besoin
  explicite, isole et revalide.

## Structure des fichiers d'environnement

| Fichier | Role |
|---|---|
| `pyproject.toml` | Source de verite des dependances et metadonnees du projet |
| `uv.lock` | Verrouillage exact des versions installees (reproductibilite) |
| `.python-version` | Baseline Python exacte du projet (`3.14.3`) |
| `.venv\` | Environnement virtuel local (non versionne, recree par `installer.bat`) |
| `requirements.txt` | Artefact de compatibilite uniquement — **ne plus modifier a la main** |

## Dependances

### Runtime (necessaires au fonctionnement)

- `flask` — framework web
- `flask-wtf` — formulaires avec protection CSRF
- `openpyxl` — lecture/ecriture de fichiers Excel
- `requests` — appels HTTP (API Legifrance)
- `pillow` — traitement d'images
- `qrcode` — generation de QR codes (avis d'echeance)
- `xhtml2pdf` — generation de PDF
- `python-docx` — generation de documents Word
- `python-dateutil` — utilitaires de dates

Dependances PDF/documents a verifier dans tout environnement aligne sur
`pyproject.toml` :

- `pdfplumber` pour l'extraction de texte PDF et la detection natif/scan
- `pypdfium2` pour les traitements PDF qui en dependent

### Developpement uniquement

- `pytest` — framework de tests

### Exclue volontairement

- `python-dotenv` — le chargement du `.env` est gere manuellement dans `legifrance_api.py` sans cette bibliotheque

## Mettre a jour les dependances

Pour ajouter une dependance runtime :

```
uv add nom-du-paquet
```

Pour ajouter une dependance de developpement :

```
uv add --group dev nom-du-paquet
```

Pour mettre a jour toutes les dependances verrouillees :

```
uv lock --upgrade
uv sync --locked
```

Pour regenerer le `requirements.txt` de compatibilite :

```
uv export --format requirements-txt > requirements.txt
```

## Garde-fous tests et SQLite

Les tests et verifications ne doivent pas ecrire dans une base reelle.

- La suite `pytest` s'appuie sur des bases SQLite de sandbox creees dans un
  repertoire temporaire (`tmp_path` / tempdir pytest).
- La fixture `db_test` patche `DB_PATH` pour rediriger l'application vers cette
  base temporaire au lieu de la base de production.
- `tests/test_pytest_isolation_prod.py` conserve un garde-fou explicite sur la
  base reelle : checksum logique stable avant/apres, verification du patch
  `DB_PATH`, et refus d'une mutation logique.
- Pour tout script `write-capable`, travailler sur copie SQLite, sauvegarde ou
  repertoire temporaire ; ne jamais executer directement sur la base reelle
  sans procedure dediee hors pytest.

## Classification L1 des scripts

La classification L1 est documentee de facon detaillee dans
`..\Audit_L1_PRE_FLIGHT.md` a la racine `Version_Unifiee_Codex`.

Resume bref :

- `lecture_seule` : lisible/executable sans ecriture ;
- `dry_run` : calcule ou prepare sans mutation finale ;
- `write_capable_non_execute` : script potentiellement mutateur, non execute
  tant qu'il n'a pas ete revalide dans une sandbox/copie adaptee.

## Verification

Un script de verification est disponible :

```
.venv\Scripts\python.exe ..\Verifications\verify_Mission_P3_Modernisation_Outillage_Environnement.py
```

Il controle la presence des fichiers de reference, la coherence de la baseline `Python 3.14.3`, le verrouillage `uv sync --locked` dans `installer.bat` et l'absence de dependance au Python global dans `lancer.bat`.

## Fonctionnalite Gemma (optionnelle, Mission P4 SM1 + SM2)

Le logiciel embarque une **IA locale Gemma** pour extraire automatiquement les
postes d'un decompte syndic dans le formulaire de regularisation. Cette
fonctionnalite est **100 % hors ligne** : aucun document n'est envoye sur
Internet, les 2 runtimes supportes sont strictement locaux.

**Depuis la SM2**, 2 runtimes locaux sont supportes au choix :

- **Ollama** (recommande si deja installe) : accede via `http://127.0.0.1:11434`.
  Utilise les modeles `gemma4:e4b`, `gemma4:e2b`, `gemma4:4b`, etc. telecharges
  via `ollama pull`. Les modeles `*-cloud` sont **exclus** systematiquement.
- **llama.cpp embarque** : binaire portable installe dans `tools/llama-cpp/`,
  modeles `.gguf` dans `tools/modeles_gemma/`. C'est le fallback automatique
  si Ollama n'est pas present.

Le mode par defaut est **Auto** : l'app choisit Ollama quand il est detecte,
sinon bascule sur llama.cpp embarque. Le bailleur peut forcer l'un ou l'autre
depuis la page `Parametres > IA locale (Gemma)`.

### Pourquoi cette fonctionnalite existe

Le bailleur recoit chaque annee un decompte de charges ventile par poste
(ordures menageres, eau froide, ascenseur, chauffage collectif, etc.). Les
saisir a la main ligne par ligne est fastidieux. Gemma lit le PDF et
pre-remplit la section "Ventilation par poste" du formulaire de regularisation
en respectant la **hierarchie categorie -> sous-postes** et le flag
**recuperable / non recuperable**. Chaque ligne detectee reste editable, et
chaque correction manuelle alimente un historique qui ameliore les extractions
suivantes (apprentissage few-shot).

### Installation — Option 1 : Ollama (recommandee)

Si vous avez deja Ollama installe :

1. Ouvrir un terminal et lancer :
   ```
   ollama pull gemma4:e4b
   ```
   (ou `gemma4:e2b` pour un PC portable avec moins de RAM)

2. Verifier la presence du modele :
   ```
   ollama list
   ```

3. Ouvrir le logiciel, aller dans **Parametres > IA locale (Gemma)**,
   cocher **Activer Gemma**, laisser le runtime sur **Auto** et sauvegarder.

4. Cliquer sur **Rafraichir la detection Ollama** — la liste des modeles
   doit apparaitre, avec le modele choisi surligne en vert.

### Installation — Option 2 : llama.cpp embarque (hors Ollama)

1. Ouvrir PowerShell dans le dossier `Application_Gestion_Locative`
2. Lancer le script d'installation :

   ```
   powershell -ExecutionPolicy Bypass -File scripts\install_gemma.ps1
   ```

3. Accepter la licence Gemma (Google - Gemma Terms of Use).
4. Le script telecharge dans `tools/` :
   - `llama-cpp/llama-server.exe` + DLLs (runtime compact)
   - `modeles_gemma/gemma-3-e2b-it-q4_k_m.gguf` (~1,5 Go, par defaut)
   - `modeles_gemma/gemma-3-4b-it-q4_k_m.gguf` (~3 Go, alternatif)

Le script est **idempotent** : relancer plusieurs fois ne casse rien, il saute
les fichiers deja presents.

### Activation

1. Ouvrir le logiciel (`lancer.bat` ou `python app.py`)
2. Aller dans **Parametres > IA locale (Gemma)**
3. Cocher **Activer Gemma**
4. Choisir le **runtime** :
   - `Auto` (recommande) — Ollama d'abord, llama.cpp embarque en fallback
   - `Ollama` — force l'usage d'Ollama (echoue si absent)
   - `llama.cpp embarque` — force l'usage du subprocess local
5. Cliquer sur **Tester la connexion** pour valider, puis **Enregistrer**.

Au prochain demarrage du logiciel, `llama-server` sera lance automatiquement
en arriere-plan. S'il echoue, Flask demarre quand meme et le bouton
`Analyser avec Gemma` reste grise.

### Changement de modele

Depuis la page Parametres > IA locale, il suffit de selectionner l'autre
modele dans la liste et de sauvegarder. Le changement prend effet au
prochain redemarrage du logiciel.

### En cas d'echec d'installation

Si `install_gemma.ps1` ne parvient pas a telecharger les fichiers (pare-feu,
connexion limitee) :

1. Telecharger manuellement les binaires llama.cpp Windows AVX2 depuis
   `https://github.com/ggml-org/llama.cpp/releases`
2. Extraire le contenu dans `tools/llama-cpp/` (doit contenir
   `llama-server.exe` + DLLs)
3. Telecharger les modeles GGUF Q4_K_M de `gemma-3-e2b-it` et `gemma-3-4b-it`
   depuis HuggingFace et les renommer en :
   - `tools/modeles_gemma/gemma-3-e2b-it-q4_k_m.gguf`
   - `tools/modeles_gemma/gemma-3-4b-it-q4_k_m.gguf`

### Licence Gemma

Les modeles Gemma sont distribues par Google sous les **Gemma Terms of Use**.
Consulter `https://ai.google.dev/gemma/terms` avant utilisation en
production. Le logiciel ne redistribue pas les poids.

### Verifier que llama-server est bien lance

Une fois Gemma active et le logiciel redemarre, ouvrir dans un navigateur :

```
http://127.0.0.1:8081/health
```

Si la reponse est `{"status":"ok"}` ou similaire, le service tourne
correctement. Sinon, consulter `app_errors.log` pour le detail.

### Contraintes de securite

- `llama-server` est **strictement lie a `127.0.0.1`** — jamais expose en
  reseau, jamais sur `0.0.0.0`.
- Aucune donnee n'est envoyee a l'exterieur pendant l'analyse.
- Le fichier PDF est sauvegarde temporairement puis supprime apres extraction.
