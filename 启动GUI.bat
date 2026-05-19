@echo off
chcp 65001 >/dev/null
title Claude Code 代理管理器
cd /d "%~dp0"
python gui.py
if errorlevel 1 (
    echo 启动失败，请检查 Python 是否安装
    pause
)
