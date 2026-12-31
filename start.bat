@echo off
rem Builds the app when its code changed, and starts it.
setlocal
cd /d "%~dp0"
set "PATH=%PATH%;%USERPROFILE%\.blood\bin"
set "APP=build\bsgen.exe"
where blood >nul 2>nul || (
  if exist "%APP%" goto run
  echo Blood builds the app and isn't installed. How to get it: https://blood-lang.org
  pause
  exit /b 1
)
powershell -NoProfile -Command "$a = Get-Item '%APP%' -ErrorAction SilentlyContinue; if (-not $a) { exit 1 }; $new = Get-ChildItem src, package.blood, package.lock -Recurse -File | Where-Object { $_.LastWriteTime -gt $a.LastWriteTime }; if ($new) { exit 1 }; exit 0"
if not errorlevel 1 goto run
echo Building the app. This happens at the first start and after an update.
if not exist build mkdir build
blood build --release -o build\bsgen.new.exe
if errorlevel 1 (
  echo The build stopped. The lines above say why.
  if not exist "%APP%" (
    pause
    exit /b 1
  )
  echo Going on with the last version that was built.
  goto run
)
move /y build\bsgen.new.exe "%APP%" >nul
:run
"%APP%" %*
if errorlevel 1 pause
