@echo off
REM ============================================================
REM  Literature Scanner — Windows launcher
REM  Called by Task Scheduler (or run manually).
REM
REM  Credentials and config are read from:
REM    %APPDATA%\literaturescanner\env.txt
REM    %APPDATA%\literaturescanner\config.toml
REM
REM  Copy env.txt and config.toml from this directory to that
REM  location and fill in your credentials before running.
REM
REM  Edit PYTHON and SCRIPT_DIR below.
REM ============================================================

REM --- Path to your Python executable ---
REM  If you installed Python from python.org, this is usually:
REM    C:\Users\YourName\AppData\Local\Programs\Python\Python3xx\python.exe
REM  Or if using conda:
REM    C:\Users\YourName\miniconda3\envs\literaturescanner\python.exe
SET PYTHON=C:\Users\YourName\AppData\Local\Programs\Python\Python312\python.exe

REM --- Path to the folder containing literature_scanner.py ---
SET SCRIPT_DIR=C:\Users\YourName\Documents\literature_scanner

REM ============================================================
REM  Do not edit below this line
REM ============================================================

cd /d "%SCRIPT_DIR%"
"%PYTHON%" literature_scanner.py >> "%SCRIPT_DIR%\scanner.log" 2>&1
