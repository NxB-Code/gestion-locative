@echo off
setlocal EnableExtensions
set "ICI=%~dp0"
REM ============================================================
REM  Lancer_Demo.bat - DEMONSTRATION du logiciel sur donnees FICTIVES
REM  Port 5050 (le vrai logiciel reste sur 5000). Aucune donnee reelle.
REM  Options : --sans-navigateur   ne pas ouvrir le navigateur
REM            --preparer-seulement  preparer le dossier sans lancer
REM ============================================================
set "SANS_NAV=0"
set "PREPARER=0"
:args
if "%~1"=="" goto args_fin
if /I "%~1"=="--sans-navigateur" set "SANS_NAV=1"
if /I "%~1"=="--preparer-seulement" set "PREPARER=1"
shift
goto args
:args_fin

set "DEMO=C:\Profils\exemple\Desktop\Projets\Gestion locative DEMO"
if defined GL_DEMO_DOSSIER set "DEMO=%GL_DEMO_DOSSIER%"
if not defined GL_DEMO_REF set "GL_DEMO_REF=master"
for %%I in ("%ICI%..") do set "REPO=%%~fI"
set "PORT=5050"

echo ============================================================
echo   GESTION LOCATIVE - DEMONSTRATION (donnees fictives)
echo ============================================================
echo.

REM --- Le dossier DEMO ne doit jamais etre le depot, le logiciel reel ni des sauvegardes ---
if /I "%DEMO%"=="%REPO%" goto err_dossier
echo %DEMO%| findstr /I /C:"Sauvegardes" >nul
if not errorlevel 1 goto err_dossier
echo %DEMO%| findstr /I /C:"(valide)" >nul
if not errorlevel 1 goto err_dossier

REM --- Python du logiciel ---
set "PY=C:\Profils\exemple\Desktop\Projets\Gestion locative (principal)\Application_Gestion_Locative\.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=%REPO%\Application_Gestion_Locative\.venv\Scripts\python.exe"
if not exist "%PY%" goto err_python

REM --- Le port 5050 doit etre libre ---
netstat -ano | findstr /R /C:":%PORT% .*LISTENING" >nul
if not errorlevel 1 goto err_port

set "TAR=%SystemRoot%\System32\tar.exe"
if not exist "%TAR%" set "TAR=tar"
where git >nul 2>nul
if errorlevel 1 goto err_git
git -C "%REPO%" rev-parse --verify --quiet %GL_DEMO_REF% >nul
if errorlevel 1 goto err_ref

REM --- Preparation (ou rafraichissement) du dossier DEMO : uniquement dans le dossier DEMO ---
echo [1/3] Preparation du dossier DEMO...
if not exist "%DEMO%" mkdir "%DEMO%"
if exist "%DEMO%\Application_Gestion_Locative" rmdir /s /q "%DEMO%\Application_Gestion_Locative"
if exist "%DEMO%\Demo" rmdir /s /q "%DEMO%\Demo"
if exist "%DEMO%\generation" rmdir /s /q "%DEMO%\generation"
git -C "%REPO%" archive %GL_DEMO_REF% Application_Gestion_Locative -o "%DEMO%\code.tar"
if errorlevel 1 goto err_extraction
"%TAR%" -x -f "%DEMO%\code.tar" -C "%DEMO%"
if errorlevel 1 goto err_extraction
del "%DEMO%\code.tar"
findstr /C:"GESTION_LOCATIVE_PORT" "%DEMO%\Application_Gestion_Locative\app.py" >nul
if errorlevel 1 goto err_pas_demo
findstr /C:"mode_demo" "%DEMO%\Application_Gestion_Locative\templates\base.html" >nul
if errorlevel 1 goto err_pas_demo
mkdir "%DEMO%\Demo"
copy /y "%ICI%generer_jeu_demo.py" "%DEMO%\Demo\" >nul
echo Dossier de demonstration FICTIF - ne contient aucune donnee reelle.> "%DEMO%\EST_UN_DOSSIER_DEMO.txt"

echo [2/3] Generation de la base fictive...
"%PY%" -B "%DEMO%\Demo\generer_jeu_demo.py" "%DEMO%\generation\gestion_demo.db" --remplacer --installer-demo
if errorlevel 1 goto err_generation

if "%PREPARER%"=="1" goto fin_preparation

echo [3/3] Lancement sur le port %PORT%...
set "GESTION_LOCATIVE_DEMO=1"
set "GESTION_LOCATIVE_HORS_IA=1"
set "GESTION_LOCATIVE_PORT=%PORT%"
if "%SANS_NAV%"=="0" start "" /min powershell -NoProfile -Command "Start-Sleep -Seconds 7; Start-Process 'http://127.0.0.1:%PORT%'"
echo.
echo Demonstration ouverte sur http://127.0.0.1:%PORT%
echo Pour ARRETER : fermez cette fenetre ou appuyez sur Ctrl+C.
echo.
cd /d "%DEMO%\Application_Gestion_Locative"
"%PY%" app.py
echo.
echo Demonstration arretee.
pause
exit /b 0

:fin_preparation
echo.
echo Dossier DEMO pret (application non lancee) : %DEMO%
exit /b 0

:err_dossier
echo [ERREUR] Dossier de demonstration refuse : %DEMO%
echo Il ne doit etre ni le depot, ni le logiciel reel, ni un dossier de sauvegardes.
goto fin_erreur
:err_python
echo [ERREUR] Python du logiciel introuvable : %PY%
echo Lancez d'abord installer.bat du logiciel.
goto fin_erreur
:err_port
echo [ERREUR] Le port %PORT% est deja utilise.
echo Une demonstration est peut-etre deja ouverte : fermez-la, puis relancez.
goto fin_erreur
:err_git
echo [ERREUR] Git est introuvable (necessaire pour extraire le code).
goto fin_erreur
:err_ref
echo [ERREUR] Branche %GL_DEMO_REF% introuvable dans le depot.
goto fin_erreur
:err_extraction
echo [ERREUR] Extraction du code impossible.
goto fin_erreur
:err_pas_demo
echo [ERREUR] La branche %GL_DEMO_REF% ne contient pas encore le mode demonstration
echo (port 5050 et bandeau). Rien n'est lance : le logiciel reel n'est jamais touche.
goto fin_erreur
:err_generation
echo [ERREUR] Generation de la base fictive impossible. Rien n'a ete lance.
goto fin_erreur
:fin_erreur
echo.
if "%PREPARER%"=="1" exit /b 1
pause
exit /b 1
