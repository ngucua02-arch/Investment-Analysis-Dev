@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo.
echo  =============================================
echo    复利罗盘 Compound Compass 一键环境初始化
echo  =============================================
echo.

where uv >nul 2>nul
if %errorlevel% neq 0 (
    echo [错误] 未检测到 uv，请先安装: winget install astral-sh.uv
    pause
    exit /b 1
)

where npm >nul 2>nul
if %errorlevel% neq 0 (
    echo [错误] 未检测到 Node.js / npm，请先安装 Node.js 20+
    pause
    exit /b 1
)

echo [1/3] 创建 Python 3.12 隔离环境并安装后端依赖...
uv venv --python 3.12 .venv
if %errorlevel% neq 0 exit /b %errorlevel%
uv pip install --python ".venv\Scripts\python.exe" -r backend\requirements.txt
if %errorlevel% neq 0 exit /b %errorlevel%

echo [2/3] 安装前端依赖并构建生产页面...
pushd frontend
call npm install
if %errorlevel% neq 0 exit /b %errorlevel%
call npm run build
if %errorlevel% neq 0 exit /b %errorlevel%
popd

echo [3/3] 运行后端核心测试校验...
".venv\Scripts\python.exe" -m pytest -v
if %errorlevel% neq 0 exit /b %errorlevel%

echo.
echo  初始化完成！现在可以双击 start.bat 启动复利罗盘。
pause
