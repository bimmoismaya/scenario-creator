@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"
echo === Pasang Scenario Creator (Windows) ===
echo Aman dijalankan berulang: langkah yang sudah beres dilewati.

rem 1. Python 3.11+
python -c "import sys;sys.exit(sys.version_info<(3,11))" >nul 2>&1
if errorlevel 1 (
  echo [1/6] Memasang Python...
  winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
  goto :restart
)
echo [1/6] Python OK

rem 2. Git for Windows (dipakai Claude Code)
where git >nul 2>&1
if errorlevel 1 (
  echo [2/6] Memasang Git...
  winget install -e --id Git.Git --accept-package-agreements --accept-source-agreements
  goto :restart
)
echo [2/6] Git OK

rem 3. Claude Code native (claude.exe), bukan npm (claude.cmd)
set "PATH=%USERPROFILE%\.local\bin;%PATH%"
set "CL="
for /f "delims=" %%i in ('where claude 2^>nul') do if not defined CL set "CL=%%i"
if /i not "%CL:~-4%"==".exe" (
  if defined CL (
    echo [3/6] Claude versi npm terdeteksi, diganti ke versi native...
    call npm uninstall -g @anthropic-ai/claude-code
  ) else (
    echo [3/6] Memasang Claude Code native...
  )
  powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://claude.ai/install.ps1 | iex"
  where claude >nul 2>&1
  if errorlevel 1 goto :restart
)
echo [3/6] Claude Code OK

rem 4. Dependensi Python
echo [4/6] Memasang dependensi Python (bisa beberapa menit)...
if not exist .venv\Scripts\python.exe python -m venv .venv
.venv\Scripts\pip install -q -r requirements.txt || goto :fail

rem 5. Skill ke Claude Code
echo [5/6] Memasang skill qa-scenario...
if not exist "%USERPROFILE%\.claude\skills" mkdir "%USERPROFILE%\.claude\skills"
rem link lama yang rusak (folder proyek dipindah) dibuang dulu; rmdir pada junction tidak menghapus isi folder proyek
if exist "%USERPROFILE%\.claude\skills\qa-scenario" if not exist "%USERPROFILE%\.claude\skills\qa-scenario\SKILL.md" rmdir "%USERPROFILE%\.claude\skills\qa-scenario"
if not exist "%USERPROFILE%\.claude\skills\qa-scenario\SKILL.md" mklink /J "%USERPROFILE%\.claude\skills\qa-scenario" "%CD%" >nul

rem 6. Konfigurasi .env
echo [6/6] Konfigurasi...
.venv\Scripts\python -X utf8 scripts\setup_env.py || goto :fail

echo.
set /p LOGGED=Sudah pernah login Claude Code di komputer ini? (y/n): 
if /i not "%LOGGED%"=="y" (
  echo Ikuti login yang muncul, lalu ketik /exit.
  claude
)
echo.
echo Memeriksa pemasangan (termasuk satu panggilan Claude kecil)...
.venv\Scripts\python -X utf8 scripts\doctor.py || goto :fail
echo.
echo SELESAI. Jalankan run.bat lalu buka http://localhost:8000
pause
exit /b 0

:restart
echo.
echo Pemasangan selesai. TUTUP jendela ini, buka Command Prompt baru, lalu jalankan setup.bat lagi.
pause
exit /b 0

:fail
echo.
echo GAGAL. Kirim pesan error di atas ke admin.
pause
exit /b 1
