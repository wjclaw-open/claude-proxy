#!/bin/bash
# 启动 Claude Code 代理服务器的脚本
# 自动处理端口占用问题

set -e

# 获取脚本所在目录
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# 检查端口占用并终止占用进程
PORT=8765
if lsof -i :$PORT > /dev/null 2>&1; then
    echo "发现端口 $PORT 被占用，正在终止占用进程..."
    lsof -ti :$PORT | xargs kill -9 2>/dev/null
    echo "已终止占用进程，正在启动代理..."
fi

# 启动代理
echo "正在启动 Claude Code 代理服务器..."
python3 proxy.py