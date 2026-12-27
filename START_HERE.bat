@echo off
chcp 65001 >nul
title Microduck
cd /d "%~dp0"
:menu
cls
echo ==========================================================
echo                 MICRODUCK  -  main menu
echo ==========================================================
echo   0   Setup (first time)          - install uv + Python env
echo.
echo   1   View 3D model               - MuJoCo viewer
echo   2   Check mass / torque         - pick servo, voltage, pose
echo   3   Rebuild BOM and open Excel
echo   4   Export plate DXF            - aluminium parts
echo   5   Extract joint frames        - Fusion skeleton dimensions
echo   6   Render model images
echo.
echo   7   Update from GitHub
echo   8   Download reference repos    - microduck_rl, runtime, Open Duck Mini
echo   9   Drive policy in sim         - experimental on Windows
echo   10  Train walking policy        - Linux/WSL2 or HF Jobs
echo   11  Build assembly guide PDF    - docs\assembly
echo   12  Refresh ready_to_use        - collect STL, STEP, DXF, PDF
echo.
echo   D   Open docs (README)          G   Open GitHub page
echo   F   Open this folder            Q   Quit
echo ==========================================================
set "SEL="
set /p SEL=Select: 
if /i "%SEL%"=="Q" exit /b 0
if "%SEL%"=="0" call "bat\setup.bat"
if "%SEL%"=="1" call "bat\view_model.bat"
if "%SEL%"=="2" call "bat\check_torque.bat"
if "%SEL%"=="3" call "bat\build_bom.bat"
if "%SEL%"=="4" call "bat\plates_dxf.bat"
if "%SEL%"=="5" call "bat\joint_frames.bat"
if "%SEL%"=="6" call "bat\render_images.bat"
if "%SEL%"=="7" call "bat\update.bat"
if "%SEL%"=="8" call "bat\get_reference_repos.bat"
if "%SEL%"=="9" call "bat\policy_sim.bat"
if "%SEL%"=="10" call "bat\train_walk.bat"
if "%SEL%"=="11" call "bat\assembly_guide.bat"
if "%SEL%"=="12" call "bat\collect_files.bat"
if /i "%SEL%"=="D" start "" "https://github.com/lsk0522/microduck#readme"
if /i "%SEL%"=="G" start "" "https://github.com/lsk0522/microduck"
if /i "%SEL%"=="F" start "" "%~dp0"
cd /d "%~dp0"
goto menu
