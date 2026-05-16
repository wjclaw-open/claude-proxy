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

:: 读取配置
set PROXY_PORT=8765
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
python -c "import json; p=r'%SETTINGS%'; cfg=json.load(open(p,'r',encoding='utf-8')); cfg['env']={'ANTHROPIC_BASE_URL':r'%PROXY_URL%','ANTHROPIC_AUTH_TOKEN':'dummy-proxy-key','ANTHROPIC_MODEL':'z-ai/glm-5.1','ANTHROPIC_DEFAULT_SONNET_MODEL':'z-ai/glm-5.1','ANTHROPIC_DEFAULT_OPUS_MODEL':'z-ai/glm-5.1','ANTHROPIC_DEFAULT_HAIKU_MODEL':'z-ai/glm-5.1'}; json.dump(cfg,open(p,'w',encoding='utf-8'),indent=2,ensure_ascii=False); print('[OK] settings.json 已更新')"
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
echo   模型: z-ai/glm-5.1
echo.
claude

:: CC 退出后：关闭代理 + 恢复 settings.json
taskkill /FI "WINDOWTITLE eq claude-proxy*" >nul 2>&1
copy /Y "%BACKUP%" "%SETTINGS%" >nul 2>&1
del "%BACKUP%" >nul 2>&1
echo 完成！配置已恢复。
pause
