@echo off
setlocal
cd /d "%~dp0"
call "scripts\lancer.cmd" evaluer --v2 12 --paires 48 --device cpu --threads 1 --seed 4102709 %*
set "resultat=%errorlevel%"
if not defined JASS_SANS_PAUSE pause
exit /b %resultat%
