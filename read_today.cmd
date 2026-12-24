@echo off
cd /d "%~dp0"
py -X utf8 reader_agent.py --clipboard --sync
pause
