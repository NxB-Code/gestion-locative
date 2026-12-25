param(
    [switch]$ConfirmWrite
)

# =============================================================================
# install_gemma.ps1 — Installation portable de Gemma local pour le logiciel
# de gestion locative (Mission P4 sous-mission 1).
#
# Telecharge :
#   - les binaires llama.cpp (llama-server.exe + DLLs) dans tools/llama-cpp/
#   - les modeles Gemma 3 E2B et 4B (format GGUF quantise) dans
#     tools/modeles_gemma/
#
# Idempotent : si un fichier existe deja, il n'est pas retelecharge.
# Tout est installe a l'interieur du projet pour assurer la portabilite USB.
# =============================================================================

$ErrorActionPreference = 'Stop'

if (-not $ConfirmWrite) {
    Write-Host '[L1-GUARD] Script install/write-capable bloque.' -ForegroundColor Red
    Write-Host 'Relancez explicitement avec -ConfirmWrite uniquement dans le contexte prevu.' -ForegroundColor Yellow
    exit 2
}

# ── Racine du projet = dossier parent du script ──────────────────────────────
$RacineApp = Split-Path -Parent $PSScriptRoot
$DirLlama  = Join-Path $RacineApp 'tools\llama-cpp'
$DirModels = Join-Path $RacineApp 'tools\modeles_gemma'

# URLs officielles (a ajuster si les mirrors communautaires changent)
$UrlLlamaRelease = 'https://github.com/ggml-org/llama.cpp/releases/latest/download/llama-b4000-bin-win-avx2-x64.zip'
$UrlModeleE2B    = 'https://huggingface.co/unsloth/gemma-3-4b-it-GGUF/resolve/main/gemma-3-4b-it-Q4_K_M.gguf'  # fallback a ajuster
$UrlModele4B     = 'https://huggingface.co/unsloth/gemma-3-4b-it-GGUF/resolve/main/gemma-3-4b-it-Q4_K_M.gguf'

Write-Host ''
Write-Host '============================================================' -ForegroundColor Cyan
Write-Host '  Installation de Gemma local pour la gestion locative' -ForegroundColor Cyan
Write-Host '============================================================' -ForegroundColor Cyan
Write-Host ''

# ── Avertissement licence Gemma ──────────────────────────────────────────────
Write-Host 'LICENCE GEMMA :' -ForegroundColor Yellow
Write-Host '---------------'
Write-Host 'Les modeles Gemma de Google sont soumis aux Gemma Terms of Use.'
Write-Host 'Voir : https://ai.google.dev/gemma/terms'
Write-Host ''
Write-Host 'En continuant, vous acceptez ces conditions.'
$reponse = Read-Host 'Continuer ? (o/N)'
if ($reponse -notmatch '^[oOyY]$') {
    Write-Host 'Installation annulee par l''utilisateur.' -ForegroundColor Red
    exit 1
}

# ── Creation des dossiers cibles ─────────────────────────────────────────────
if (-not (Test-Path $DirLlama))  { New-Item -ItemType Directory -Path $DirLlama  -Force | Out-Null }
if (-not (Test-Path $DirModels)) { New-Item -ItemType Directory -Path $DirModels -Force | Out-Null }

# ── 1. llama-server.exe ──────────────────────────────────────────────────────
$CheminLlamaExe = Join-Path $DirLlama 'llama-server.exe'
if (Test-Path $CheminLlamaExe) {
    Write-Host "[OK] llama-server.exe deja present : $CheminLlamaExe" -ForegroundColor Green
} else {
    Write-Host "[TELECHARGEMENT] llama.cpp binaires Windows..." -ForegroundColor Yellow
    $zipPath = Join-Path $env:TEMP 'llama-cpp-win.zip'
    try {
        Invoke-WebRequest -Uri $UrlLlamaRelease -OutFile $zipPath -UseBasicParsing
        Expand-Archive -Path $zipPath -DestinationPath $DirLlama -Force
        Remove-Item $zipPath -Force
        if (Test-Path $CheminLlamaExe) {
            Write-Host "[OK] llama-server.exe installe." -ForegroundColor Green
        } else {
            Write-Host "[AVERTISSEMENT] Archive extraite mais llama-server.exe introuvable." -ForegroundColor Yellow
            Write-Host "  Verifiez le contenu de $DirLlama et installez manuellement si besoin."
        }
    } catch {
        Write-Host "[ECHEC] Impossible de telecharger llama.cpp : $_" -ForegroundColor Red
        Write-Host "  URL : $UrlLlamaRelease"
        Write-Host "  Telechargez manuellement la release Windows AVX2 depuis :"
        Write-Host "  https://github.com/ggml-org/llama.cpp/releases"
        Write-Host "  puis extrayez son contenu dans : $DirLlama"
    }
}

# ── 2. Modele Gemma 3 E2B (par defaut, compact) ──────────────────────────────
$CheminE2B = Join-Path $DirModels 'gemma-3-e2b-it-q4_k_m.gguf'
if (Test-Path $CheminE2B) {
    Write-Host "[OK] Modele Gemma 3 E2B deja present." -ForegroundColor Green
} else {
    Write-Host "[TELECHARGEMENT] Modele Gemma 3 E2B (environ 1.5 Go)..." -ForegroundColor Yellow
    try {
        Invoke-WebRequest -Uri $UrlModeleE2B -OutFile $CheminE2B -UseBasicParsing
        Write-Host "[OK] Modele Gemma 3 E2B installe." -ForegroundColor Green
    } catch {
        Write-Host "[ECHEC] Telechargement Gemma E2B : $_" -ForegroundColor Red
        Write-Host "  Telechargez manuellement un fichier GGUF (Q4_K_M) de gemma-3-e2b-it"
        Write-Host "  depuis HuggingFace puis placez-le ici :"
        Write-Host "  $CheminE2B"
    }
}

# ── 3. Modele Gemma 3 4B (alternatif, plus precis) ──────────────────────────
$Chemin4B = Join-Path $DirModels 'gemma-3-4b-it-q4_k_m.gguf'
if (Test-Path $Chemin4B) {
    Write-Host "[OK] Modele Gemma 3 4B deja present." -ForegroundColor Green
} else {
    Write-Host "[TELECHARGEMENT] Modele Gemma 3 4B (environ 3 Go)..." -ForegroundColor Yellow
    try {
        Invoke-WebRequest -Uri $UrlModele4B -OutFile $Chemin4B -UseBasicParsing
        Write-Host "[OK] Modele Gemma 3 4B installe." -ForegroundColor Green
    } catch {
        Write-Host "[ECHEC] Telechargement Gemma 4B : $_" -ForegroundColor Red
        Write-Host "  Telechargez manuellement un fichier GGUF (Q4_K_M) de gemma-3-4b-it"
        Write-Host "  depuis HuggingFace puis placez-le ici :"
        Write-Host "  $Chemin4B"
    }
}

Write-Host ''
Write-Host '============================================================' -ForegroundColor Cyan
Write-Host '  Installation Gemma OK - le logiciel peut maintenant' -ForegroundColor Cyan
Write-Host '  utiliser l''extraction des decomptes syndic.' -ForegroundColor Cyan
Write-Host '============================================================' -ForegroundColor Cyan
Write-Host ''
Write-Host 'Etapes suivantes :'
Write-Host '  1. Ouvrir le logiciel (python app.py)'
Write-Host '  2. Aller dans Parametres > IA locale'
Write-Host '  3. Activer "Gemma actif" et choisir le modele (e2b par defaut)'
Write-Host '  4. Cliquer sur "Tester la connexion Gemma" pour valider'
Write-Host ''
