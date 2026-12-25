@echo off
setlocal
cd /d "%~dp0"
set "JASS_DEFI=1"
call "scripts\lancer.cmd" --tirages 32 --paires 32 %*
set "resultat=%errorlevel%"
if not defined JASS_SANS_PAUSE pause
exit /b %resultat%
