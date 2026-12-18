@echo off
setlocal
python "%~dp0zip_csv_python.py"
exit /b %errorlevel%
