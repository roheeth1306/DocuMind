@echo off
rem Starts DocuMind on Windows. First run creates the virtual environment.
if not exist venv (
    python -m venv venv
)
call venv\Scripts\activate
pip install -r requirements.txt
python server.py
pause
