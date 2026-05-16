# Claude Code Proxy — Anthropic → OpenAI 转换代理

让 Claude Code 通过 OpenAI 兼容的中转站使用任意模型。

## 原理

```
Claude Code → (Anthropic API 格式) → 本代理 → (OpenAI 格式) → 中转站 → 模型
```

## 快速开始

### 1. 安装依赖

```bash
pip install aiohttp
```

### 2. 启动代理

**Windows:**
双击 `start.bat`

**Linux/Mac:**
```bash
python3 proxy.py
```

### 3. 配置 Claude Code

```bash
# Windows CMD
set ANTHROPIC_BASE_URL=http://127.0.0.1:8765
set ANTHROPIC_API_KEY=你的中转站密钥
claude

# Linux/Mac
export ANTHROPIC_BASE_URL=http://127.0.0.1:8765
export ANTHROPIC_API_KEY=你的中转站密钥
claude
```

## 自定义配置

编辑 `proxy.py` 顶部的配置，或通过环境变量：

| 环境变量 | 默认值 | 说明 |
|---------|--------|------|
| `RELAY_BASE_URL` | `https://one-api-production-883e.up.railway.app/v1` | 中转站地址 |
| `RELAY_API_KEY` | (内置密钥) | 中转站 API Key |
| `RELAY_MODEL` | `z-ai/glm-5.1` | 模型名称 |
| `PROXY_PORT` | `8765` | 本地代理端口 |
| `DEBUG` | `0` | 设为 `1` 打印调试日志 |

## 功能

- ✅ Anthropic Messages API ↔ OpenAI Chat Completions 格式双向转换
- ✅ 流式 (SSE) 和非流式响应
- ✅ 工具调用 (function calling) 双向转换
- ✅ 系统消息、多模态内容 (文本+图片)
- ✅ 停止原因映射 (stop_reason)
- ✅ 透传 API Key (请求头优先，配置兜底)

## 注意事项

- 代理需要一直运行，关了 Claude Code 就连不上了
- 不同模型的工具调用能力不同，glm-5.1 的工具调用可能不如 Claude 准确
- 如果遇到格式解析错误，开启 `DEBUG=1` 查看详细日志
