@echo off
cd /d "%~dp0"
where py >nul 2>nul && (set "PYTHON=py -3") || (set "PYTHON=python")
%PYTHON% --version >nul 2>nul || (
  echo Python isn't installed. Get it with:  winget install Python.Python.3.12
  pause
  exit /b 1
)
%PYTHON% launch.py %*
if errorlevel 1 pause
