@echo off
chcp 65001 >nul
title Claude Code 中转代理

:: 检查python
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python 不在 PATH 中！
    pause
    exit /b 1
)
echo [OK] Python 可用

:: 从 config.env 读取配置
for /f "usebackq tokens=* delims=" %%a in ("%~dp0config.env") do (
    for /f "tokens=1,2 delims==" %%b in ("%%a") do (
        if /i "%%b"=="RELAY_MODEL" set RELAY_MODEL=%%c
        if /i "%%b"=="PROXY_PORT" set RELAY_PORT=%%c
    )
)
if "%RELAY_MODEL%"=="" set RELAY_MODEL=z-ai/glm-5.1
if "%RELAY_PORT%"=="" set RELAY_PORT=8765

set PROXY_PORT=%RELAY_PORT%
set PROXY_URL=http://127.0.0.1:%PROXY_PORT%

:: 备份 settings.json
set SETTINGS=%USERPROFILE%\.claude\settings.json
set BACKUP=%USERPROFILE%\.claude\settings.json.bak
if not exist "%SETTINGS%" (
    echo [ERROR] settings.json 不存在: %SETTINGS%
    pause
    exit /b 1
)
copy /Y "%SETTINGS%" "%BACKUP%" >nul 2>&1
echo [OK] settings.json 已备份

:: 用 python 自动改 settings.json
python -c "import json; p=r'%SETTINGS%'; cfg=json.load(open(p,'r',encoding='utf-8')); model=r'%RELAY_MODEL%'; cfg['env']={'ANTHROPIC_BASE_URL':r'%PROXY_URL%','ANTHROPIC_AUTH_TOKEN':'dummy-proxy-key','ANTHROPIC_MODEL':model,'ANTHROPIC_DEFAULT_SONNET_MODEL':model,'ANTHROPIC_DEFAULT_OPUS_MODEL':model,'ANTHROPIC_DEFAULT_HAIKU_MODEL':model}; json.dump(cfg,open(p,'w',encoding='utf-8'),indent=2,ensure_ascii=False); print('[OK] settings.json 已更新')"
if errorlevel 1 (
    echo [ERROR] 更新 settings.json 失败
    pause
    exit /b 1
)

:: 启动代理（后台最小化）
echo [1/2] 启动代理 (%PROXY_URL%)...
start "claude-proxy" /min python proxy.py
timeout /t 2 >nul

:: 启动 CC
echo [2/2] 启动 Claude Code...
echo.
echo   代理: %PROXY_URL%
echo   模型: %RELAY_MODEL%
echo.
claude

:: CC 退出后：关闭代理 + 恢复 settings.json
taskkill /FI "WINDOWTITLE eq claude-proxy*" >nul 2>&1
copy /Y "%BACKUP%" "%SETTINGS%" >nul 2>&1
del "%BACKUP%" >nul 2>&1
echo 完成！配置已恢复。
pause