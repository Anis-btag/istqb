@echo off
call .venv\Scripts\activate
rem Skip Streamlit's one-time e-mail prompt
if not exist "%USERPROFILE%\.streamlit\credentials.toml" (
  mkdir "%USERPROFILE%\.streamlit" 2>nul
  (echo [general]& echo email = "") > "%USERPROFILE%\.streamlit\credentials.toml"
)
streamlit run interface\app.py
