@echo off
setlocal

cd /d "%~dp0"

set "PY_EXE=%~dp0.venv\Scripts\python.exe"
if not exist "%PY_EXE%" set "PY_EXE=python"
echo Using Python: %PY_EXE%
if "%LOCAL_LLM_PORT_FALLBACKS%"=="" set "LOCAL_LLM_PORT_FALLBACKS=20"
echo Port fallback slots: %LOCAL_LLM_PORT_FALLBACKS%
echo.
echo ipconfig:
ipconfig
echo.

if not exist "config.yaml" (
  if exist "config.example.yaml" (
    copy /Y "config.example.yaml" "config.yaml" >nul
    echo Created config.yaml from config.example.yaml
  ) else (
    echo Missing config.example.yaml and config.yaml
    exit /b 1
  )
)

echo Upgrading pip...
"%PY_EXE%" -m pip install -U pip
if errorlevel 1 (
  echo Failed to upgrade pip.
  exit /b 1
)

echo Installing project dependencies (editable)...
"%PY_EXE%" -m pip install -e .
if errorlevel 1 (
  echo Failed to install dependencies.
  exit /b 1
)

set "LOCAL_LLM_CONFIG=config.yaml"

"%PY_EXE%" -m app.main
set "CODE=%ERRORLEVEL%"

if not "%CODE%"=="0" (
  echo.
  echo App exited with code %CODE%.
)

exit /b %CODE%
