@echo off
rem Windows launcher for claude-qwen (a Python script next to this file).
where py >nul 2>nul
if %errorlevel%==0 (py -3 "%~dp0claude-qwen" %*) else (python "%~dp0claude-qwen" %*)
exit /b %errorlevel%
