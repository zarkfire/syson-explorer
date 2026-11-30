@echo off
REM Lance l'explorateur SysML v2 (Windows). Cree le venv et installe les dependances au 1er lancement.
cd /d "%~dp0"
if not exist .venv (
    python -m venv .venv || (echo Python 3.11+ requis & exit /b 1)
    call .venv\Scripts\activate
    pip install -r requirements.txt
) else (
    call .venv\Scripts\activate
)
if not exist .env copy .env.example .env >nul
streamlit run app.py
