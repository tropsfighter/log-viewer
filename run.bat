@echo off
setlocal EnableExtensions
cd /d "%~dp0"

if not defined PORT set "PORT=3000"
if not defined LOGS_DIR set "LOGS_DIR=sample-logs"

set "PY="
where py >nul 2>&1
if not errorlevel 1 set "PY=py -3"
if not defined PY where python >nul 2>&1
if not errorlevel 1 if not defined PY set "PY=python"
if not defined PY (
  echo [错误] 未找到 Python。请安装 Python 3 并勾选 "Add to PATH"，或确保 py 启动器可用。
  pause
  exit /b 1
)

echo 启动后端 ^(Python，托管前端静态资源^)… 端口 %PORT%
echo 工作目录: %CD%
start "Log viewer backend" /D "%~dp0" cmd /k "set PORT=%PORT%& set LOGS_DIR=%LOGS_DIR%& %PY% backend\server.py"

echo 等待服务就绪…
timeout /t 3 /nobreak >nul

echo 打开浏览器: 前端首页 与 OpenAPI 文档 ^(使用 127.0.0.1 避免 localhost IPv6 连不上^)
start "" "http://127.0.0.1:%PORT%/"
start "" "http://127.0.0.1:%PORT%/openapi.html"

echo.
echo 后端窗口标题为 "Log viewer backend"，关闭该窗口即停止服务。
endlocal
