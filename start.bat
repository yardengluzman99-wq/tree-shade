@echo off
cd /d "%~dp0"
start "" http://localhost:8780
"%LOCALAPPDATA%\Programs\Python\Python313\python.exe" -m http.server 8780 --bind 127.0.0.1
