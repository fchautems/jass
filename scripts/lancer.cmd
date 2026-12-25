@echo off
setlocal
cd /d "%~dp0.."
if not exist ".local\temp" mkdir ".local\temp"
set "TEMP=%CD%\.local\temp"
set "TMP=%TEMP%"
set "TMPDIR=%TEMP%"
set "PIP_NO_CACHE_DIR=1"
set "PIP_DISABLE_PIP_VERSION_CHECK=1"
set "PYTHONUTF8=1"
set "PYTHONNOUSERSITE=1"
set "PYTHONPATH=%CD%\src"
set "TORCH_HOME=%CD%\.local\torch"
set "CUDA_CACHE_PATH=%CD%\.local\cuda"
set "TORCHINDUCTOR_CACHE_DIR=%CD%\.local\inductor"
set "TRITON_CACHE_DIR=%CD%\.local\triton"
if "%~1"=="installer" goto installation
if exist ".venv\Scripts\python.exe" goto pret
if "%~1"=="jouer" goto autonome
echo Lancer INSTALLER.bat avant cet outil.
exit /b 1
:pret
if not defined JASS_SANS_PAUSE if not defined JASS_SUIVI set "JASS_SUIVI=1"
if defined JASS_MODE_POSSESSION goto possession
if defined JASS_DEFI goto defi
if "%~1"=="runpod" goto nuage
".venv\Scripts\python.exe" jass.py %*
exit /b %errorlevel%
:possession
".venv\Scripts\python.exe" -m jass_chibre.teacher %*
exit /b %errorlevel%
:defi
".venv\Scripts\python.exe" scripts\stammtisch.py --champion %*
exit /b %errorlevel%
:nuage
".venv\Scripts\python.exe" scripts\runpod.py %*
exit /b %errorlevel%
:autonome
python -c "import sys;sys.exit(sys.version_info < (3,11))" >nul 2>&1
if errorlevel 1 goto autonome_py
python jass.py %*
exit /b %errorlevel%
:autonome_py
py -3 jass.py %*
exit /b %errorlevel%
:installation
if exist ".venv\Scripts\python.exe" goto dependances
python -c "import sys;sys.exit(not (3,11) <= sys.version_info[:2] <= (3,13))" >nul 2>&1
if errorlevel 1 goto installation_py
python -m venv .venv
if errorlevel 1 goto echec
goto dependances
:installation_py
py -3.12 -m venv .venv
if errorlevel 1 goto echec
:dependances
".venv\Scripts\python.exe" scripts\installer.py %*
exit /b %errorlevel%
:echec
echo Installer Python 3.12 x64 avec l'option PATH, puis relancer INSTALLER.bat.
exit /b 1
