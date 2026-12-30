@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  echo [1/2] Python environment bana rahe hain... thoda time lagega.
  py -3 -m venv .venv
  ".venv\Scripts\python.exe" -m pip install --upgrade pip
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
)

echo [2/2] App start ho rahi hai... browser khud khul jayega.
".venv\Scripts\python.exe" app.py
pause
