@echo off
REM ============================================================
REM  Literature Scanner — Windows launcher
REM  Called by Task Scheduler (or run manually).
REM
REM  Edit the three SET lines below before first use.
REM ============================================================

REM --- Path to your Python executable ---
REM  If you installed Python from python.org, this is usually:
REM    C:\Users\YourName\AppData\Local\Programs\Python\Python3xx\python.exe
REM  Or if using conda:
REM    C:\Users\YourName\miniconda3\envs\litscanner\python.exe
SET PYTHON=C:\Users\YourName\AppData\Local\Programs\Python\Python312\python.exe

REM --- Path to the folder containing literature_scanner.py ---
SET SCRIPT_DIR=C:\Users\YourName\Documents\literature_scanner

REM --- Your work Anthropic server URL ---
SET ANTHROPIC_BASE_URL=https://your-work-server/api/

REM --- Your API key or token ---
SET ANTHROPIC_API_KEY=your-key-here

REM ============================================================
REM  Do not edit below this line
REM ============================================================

cd /d "%SCRIPT_DIR%"
"%PYTHON%" literature_scanner.py >> "%SCRIPT_DIR%\scanner.log" 2>&1
