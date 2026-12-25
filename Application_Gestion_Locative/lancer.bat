@echo off
setlocal
cd /d "%~dp0"

REM Mode explicite de demarrage sans moteur ni telechargement IA.
if /I "%~1"=="--hors-ia" set "GESTION_LOCATIVE_HORS_IA=1"

echo ============================================================
echo   GESTION LOCATIVE - Demarrage
echo ============================================================
echo.

REM --- Installation absente, coupee (Internet perdu) ou Python retire : dit avant tout le reste ---
if not exist ".venv\Scripts\python.exe" goto installation_incomplete
.venv\Scripts\python.exe installation_complete.py
if not "%ERRORLEVEL%"=="0" goto installation_incomplete

REM --- Le port repond deja : un autre logiciel est ouvert, le navigateur montrerait le sien ---
set "PORT_LOGICIEL=%GESTION_LOCATIVE_PORT%"
if not defined PORT_LOGICIEL set "PORT_LOGICIEL=5000"
.venv\Scripts\python.exe port_occupe.py
if "%ERRORLEVEL%"=="3" (
    echo [ARRET] Un logiciel de gestion locative est deja ouvert, peut-etre l'ancien.
    echo Fermez son autre fenetre noire, puis recommencez.
    echo Si vous n'en voyez aucune, redemarrez l'ordinateur, puis recommencez.
    echo.
    pause
    exit /b 1
)

REM --- Le navigateur s'ouvre quand le logiciel repond (ouvrir_navigateur.py), jamais avant ---
set "GESTION_LOCATIVE_OUVRIR_NAVIGATEUR=1"
echo Le logiciel se prepare. Votre navigateur s'ouvrira tout seul.
echo Laissez cette fenetre ouverte : la fermer arrete le logiciel.
echo.
.venv\Scripts\python.exe app.py
echo.
echo Le logiciel est arrete. Vous pouvez fermer cette fenetre.
pause
exit /b

:installation_incomplete
echo [ARRET] L'installation n'est pas terminee.
if exist "REPRENDRE.txt" goto incomplete_restauree
echo Lancez "1 - Installer (une seule fois)", avec Internet, puis recommencez.
goto incomplete_fin
:incomplete_restauree
echo Lancez "installer.bat", dans ce dossier, avec Internet, puis recommencez.
:incomplete_fin
echo Vos donnees ne sont pas touchees.
echo.
pause
exit /b 1
