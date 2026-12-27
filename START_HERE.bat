@echo off
rem Microduck manager. Everything is behind this one file.
chcp 65001 >nul
title Microduck
cd /d "%~dp0"
set "PATH=%USERPROFILE%\.local\bin;%PATH%"
set "MD_PY=%~dp0.venv\Scripts\python.exe"
if /i "%~1"=="setup" call "bat\setup.bat"
where uv >nul 2>nul
if errorlevel 1 call "bat\setup.bat"
if not exist "%MD_PY%" call "bat\setup.bat"
if not exist "%MD_PY%" (
  echo [x] Setup did not finish. Check your internet connection and run START_HERE.bat again.
  pause
  exit /b 1
)
rem Picks up new packages after an update. Takes under a second when nothing changed.
uv sync --quiet
if errorlevel 1 echo [!] Could not refresh packages. Starting with the ones already installed.
rem One block on purpose: cmd reads it whole, so an update may replace this file while the menu runs.
(
  "%MD_PY%" -X utf8 "%~dp0tools\manager\main.py" %MD_ARGS%
  if errorlevel 44 (
    pause
    exit /b
  )
  if errorlevel 43 (
    "%~f0" setup
    exit /b
  )
  if errorlevel 42 (
    "%~f0"
    exit /b
  )
  if errorlevel 1 pause
  exit /b
)
