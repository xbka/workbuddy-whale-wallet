@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PYX="
for /f "delims=" %%i in ('where python.exe 2^>nul') do if not defined PYX set "PYX=%%i"
if not defined PYX (
  for /d %%d in ("%USERPROFILE%\.workbuddy\binaries\python\versions\*") do if not defined PYX if exist "%%d\python.exe" set "PYX=%%d\python.exe"
)
if not defined PYX (
  where py >nul 2>&1 && set "USE_PY=1"
)
if not defined PYX if defined USE_PY (
  py -3 "%~dp0deploy.py" %*
  pause
  exit /b %errorlevel%
)
if not defined PYX (
  echo [FAIL] 没找到任何 Python，请先安装 Python 3: https://www.python.org/downloads/
  pause
  exit /b 1
)
"%PYX%" "%~dp0deploy.py" %*
pause
