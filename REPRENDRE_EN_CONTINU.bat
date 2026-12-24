@echo off
setlocal
cd /d "%~dp0"
echo Apprentissage par equipes en continu. Pour sauvegarder et quitter, appuyez une fois sur Ctrl+C.
echo Attendez la confirmation de sauvegarde avant de fermer la fenetre.
.\REPRENDRE.bat --continu %*
