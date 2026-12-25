@echo off
setlocal
cd /d "%~dp0"
echo V2 - Jeu et deduction sur les memes donnes. Bouton d'arret dans le suivi ou Ctrl+C ici.
echo Attendez la confirmation de sauvegarde avant de fermer la fenetre.
.\REPRENDRE.bat --continu %*
