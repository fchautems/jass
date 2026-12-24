@echo off
setlocal
cd /d "%~dp0"
call "scripts\lancer.cmd" statistiques %*
set "resultat=%errorlevel%"
if not defined JASS_SANS_PAUSE pause
exit /b %resultat%
