@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PYW="
if exist "%~dp0pythonw-path.txt" set /p PYW=<"%~dp0pythonw-path.txt"
if defined PYW if not exist "%PYW%" set "PYW="
if defined PYW goto :launch
for /f "delims=" %%i in ('where pythonw.exe 2^>nul') do if not defined PYW call :tryexe "%%i"
for /f "delims=" %%i in ('where python.exe 2^>nul') do if not defined PYW call :tryexe "%%~dpi\pythonw.exe"
call :trydir "%LOCALAPPDATA%\Programs\Python"
for %%R in ("%USERPROFILE%\miniconda3" "%USERPROFILE%\anaconda3" "%USERPROFILE%\miniforge3" "%USERPROFILE%\mambaforge" "C:/ProgramData/miniconda3" "C:/ProgramData/anaconda3" "C:/Miniconda3" "C:/Anaconda3") do (
  if not defined PYW call :tryexe "%%~R\pythonw.exe"
  if not defined PYW call :trydir "%%~R\envs"
)
if not defined PYW call :tryexe "%USERPROFILE%\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\pythonw.exe"
if not defined PYW call :trydir "%USERPROFILE%\.workbuddy\binaries\python\versions"

:launch
if not defined PYW (
  echo [FAIL] 没找到带 tkinter + Pillow 的 Python，无法启动大肥鱼钱包。
  echo        请安装 Python 3（python.org 版本自带 tkinter），再在 WorkBuddy 里说「打开大肥鱼钱包」，
  echo        或运行: python scripts\deploy.py
  pause
  exit /b 1
)
echo %PYW%>"%~dp0pythonw-path.txt"
start "" "%PYW%" "%~dp0watchdog.py"
exit /b 0

:trydir
if not exist "%~1" goto :eof
for /d %%d in ("%~1\*") do if not defined PYW call :tryexe "%%d\pythonw.exe"
goto :eof

:tryexe
if defined PYW goto :eof
if not exist "%~1" goto :eof
set "PYX=%~1"
set "PYX=%PYX:pythonw.exe=python.exe%"
if not exist "%PYX%" goto :eof
"%PYX%" -c "import tkinter, PIL.ImageTk" >nul 2>&1
if errorlevel 1 goto :eof
set "PYW=%~1"
goto :eof
