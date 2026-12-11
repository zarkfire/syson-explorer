@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set "PY="
for %%V in (3.12 3.11 3.13) do (
  if not defined PY (
    py -%%V -c "import sys" >nul 2>&1 && set "PY=py -%%V"
  )
)
if not defined PY (
  python -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1 && set "PY=python"
)
if not defined PY (
  echo.
  echo   SysON Explorer demande Python 3.11 ou plus recent, introuvable sur cet ordinateur.
  echo   1. Installez Python depuis https://www.python.org/downloads/
  echo      ^(cochez "Add python.exe to PATH" pendant l'installation^)
  echo   2. Relancez ce fichier.
  echo   Note : le "python" propose par le Microsoft Store ne convient qu'une fois reellement installe.
  echo.
  pause
  exit /b 1
)
%PY% scripts\bootstrap.py %*
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" (
  echo.
  echo   Le lancement a echoue ^(code %RC%^). Les messages ci-dessus expliquent la cause.
  pause
)
exit /b %RC%
