@echo off
setlocal
cd /d "%~dp0"

if exist "..\.venv\Scripts\streamlit.exe" (
    "..\.venv\Scripts\streamlit.exe" run frontend/streamlit_app.py
) else (
    streamlit run frontend/streamlit_app.py
)
