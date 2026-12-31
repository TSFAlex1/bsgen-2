@echo off
rem Starts the app. What it needs is set up on the first start; see scripts\start.ps1.
rem An update can change this file while it runs, so all of it is one line.
powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start.ps1" %* || pause & exit /b
