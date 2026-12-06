@echo off
rem DevFlow AI command line for Windows. Usage: devflow check [options]
rem Example (from any Git repository): C:\DevFlowAI-Clean\devflow.bat check --ai
setlocal
set "DEVFLOW_CWD=%CD%"
pushd "%~dp0backend"
"%~dp0backend\.venv\Scripts\python.exe" -m app.cli %*
set "CODE=%ERRORLEVEL%"
popd
exit /b %CODE%
