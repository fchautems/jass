@echo off
setlocal
cd /d "%~dp0"
set "JASS_MODE_POSSESSION=1"
call "scripts\lancer.cmd" --lots 32 --conseils 0 %*
set "resultat=%errorlevel%"
if not defined JASS_SANS_PAUSE pause
exit /b %resultat%
