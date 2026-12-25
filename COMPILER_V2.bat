@echo off
setlocal
cd /d "%~dp0"
if not exist ".local\temp" mkdir ".local\temp"
set "TEMP=%CD%\.local\temp"
set "TMP=%TEMP%"
set "TMPDIR=%TEMP%"
set "PYTHONPATH=%CD%\src"
set "OMP_NUM_THREADS=3"
cmake -S native -B build/v2 -A x64 || goto erreur
cmake --build build/v2 --config Release || goto erreur
".venv\Scripts\python.exe" -B scripts\validate_native.py --donnes 1200 --encodage || goto erreur
echo V2 disponible dans JOUER.bat.
if not defined JASS_SANS_PAUSE pause
exit /b 0
:erreur
echo Fermer les tables actives. Verifier CMake, Visual Studio C++ x64 et INSTALLER.bat.
if not defined JASS_SANS_PAUSE pause
exit /b 1
