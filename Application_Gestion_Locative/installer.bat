@echo off
setlocal
cd /d "%~dp0"

echo ============================================================
echo   INSTALLATION - Gestion Locative
echo ============================================================
echo.

REM --- uv vient d'etre installe : cette fenetre peut ne pas encore le connaitre ---
if exist "%USERPROFILE%\.local\bin\uv.exe" set "PATH=%USERPROFILE%\.local\bin;%PATH%"
REM --- L'outil uv manque encore apres la tentative du lanceur : pas d'Internet ---
where uv >nul 2>&1
if errorlevel 1 goto echec

echo Installation des composants, avec Internet. Cela peut prendre quelques minutes.
echo.
call uv sync --locked
if errorlevel 1 goto echec

REM --- Le succes n'est dit qu'une fois chaque composant present ---
.venv\Scripts\python.exe installation_complete.py
if not "%ERRORLEVEL%"=="0" goto echec

echo.
echo ============================================================
echo   INSTALLATION TERMINEE
echo ============================================================
echo.
REM --- Dossier restaure (REPRENDRE.txt) : les lanceurs du kit ouvriraient une AUTRE base ---
if exist "REPRENDRE.txt" goto reussite_restauree
echo Ouvrez le logiciel avec "2 - Ouvrir Gestion locative".
goto reussite_fin
:reussite_restauree
echo Ouvrez le logiciel avec "lancer.bat", dans ce dossier.
:reussite_fin
echo.
pause
exit /b 0

:echec
echo.
echo [ARRET] L'installation n'est pas terminee : Internet est necessaire.
if exist "REPRENDRE.txt" goto echec_restaure
echo Verifiez la connexion, puis relancez "1 - Installer (une seule fois)".
goto echec_fin
:echec_restaure
echo Verifiez la connexion, puis relancez "installer.bat", dans ce dossier.
:echec_fin
echo Si le message revient, prevenez la personne qui a installe le logiciel.
pause
exit /b 1
