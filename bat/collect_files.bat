@echo off
chcp 65001 >nul
setlocal
title Microduck - refresh ready_to_use
call "%~dp0_env.bat" || (pause & exit /b 1)
echo ================================================
echo  Refresh ready_to_use\ from the newest design files
echo  (print STL, part STEP, assembly STEP, CNC plates, guide PDF)
echo ================================================
uv run python cad\tools\collect_ready_files.py
if errorlevel 1 (
  echo [x] Failed. Close Bambu Studio, Fusion and PDF viewers, then try again.
  pause
  exit /b 1
)
start "" "ready_to_use"
pause
