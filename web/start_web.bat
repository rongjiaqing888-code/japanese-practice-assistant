@echo off
cd /d "%~dp0"
echo 日语修行助手 网页版： http://127.0.0.1:8765/
py -m http.server 8765
pause