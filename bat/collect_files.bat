@echo off
chcp 65001 >nul
setlocal
title Microduck - collect part STEP files
call "%~dp0_env.bat" || (pause & exit /b 1)
echo ================================================
echo  Copy the newest part STEP files into one folder
echo  (hardware\design\step_files\parts)
echo ================================================
uv run python tools\design\collect_step_parts.py
if errorlevel 1 (
  echo [x] Failed. Close Bambu Studio and Fusion, then try again.
  pause
  exit /b 1
)
start "" "hardware\design\step_files"
pause
