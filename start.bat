@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo.
echo  =============================================
echo    复利罗盘 Compound Compass 正在启动...
echo    访问地址: http://127.0.0.1:8765
echo    关闭此窗口即可停止服务
echo  =============================================
echo.
start "" "http://127.0.0.1:8765"
".venv\Scripts\python.exe" -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8765
pause
