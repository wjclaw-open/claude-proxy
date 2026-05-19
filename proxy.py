#!/usr/bin/env python3
"""
Claude Code 中转代理服务器
将 Anthropic Messages API 请求转换为 OpenAI Chat Completions 格式
支持任何 OpenAI 兼容的中转站（one-api、new-api 等）
"""

import asyncio
import json
import time
import uuid
import os
import sys
from pathlib import Path
from aiohttp import web, ClientSession
import aiohttp

# ============================================================
# 加载配置文件 config.env（与 proxy.py 同目录）
# ============================================================
def load_config():
    config = {}
    config_path = Path(__file__).parent / "config.env"
    if config_path.exists():
        with open(config_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                if "=" in line:
                    key, value = line.split("=", 1)
                    config[key.strip()] = value.strip()
    return config

_config = load_config()

def get(key, default):
    return os.environ.get(key, _config.get(key, default))

RELAY_BASE_URL = get("RELAY_BASE_URL", "https://integrate.api.nvidia.com/v1")
RELAY_API_KEY = get("RELAY_API_KEY", "")
RELAY_MODEL = get("RELAY_MODEL", "deepseek-v3-250324")
PROXY_PORT = int(get("PROXY_PORT", "8765"))
DEBUG = get("DEBUG", "0") == "1"

# ============================================================
# 格式转换: Anthropic → OpenAI
# ============================================================
def convert_anthropic_to_openai(body):
    messages = []
    if "system" in body:
        sys = body["system"]
        if isinstance(sys, list):
            sys = "\n".join(b.get("text", b) if isinstance(b, dict) else str(b) for b in sys)
        messages.append({"role": "system", "content": str(sys)})

    for msg in body.get("messages", []):
        role = msg.get("role", "user")
        content = extract_content(msg.get("content", ""))
        messages.append({"role": role, "content": content})

    out = {"model": RELAY_MODEL, "messages": messages}
    for k in ["max_tokens", "temperature", "top_p"]:
        if k in body:
            out[k] = body[k]
    if "stop_sequences" in body:
        out["stop"] = body["stop_sequences"]

    if "tools" in body:
        out["tools"] = [{"type": "function", "function": {"name": t["name"], "description": t.get("description", ""), "parameters": t.get("input_schema", {})}} for t in body["tools"]]

    return out

def extract_content(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for b in content:
            if not isinstance(b, dict):
                parts.append(str(b))
            elif b.get("type") == "text":
                parts.append(b.get("text", ""))
            elif b.get("type") == "tool_use":
                parts.append(f"[Tool: {b.get('name','')}]\n{json.dumps(b.get('input',{}), ensure_ascii=False)}")
            elif b.get("type") == "tool_result":
                rc = b.get("content", "")
                if isinstance(rc, list):
                    for i in rc:
                        if isinstance(i, dict) and i.get("type") == "text":
                            parts.append(i["text"])
                elif isinstance(rc, str):
                    parts.append(rc)
        return "\n".join(parts) if parts else ""
    return str(content)

# ============================================================
# 格式转换: OpenAI → Anthropic
# ============================================================
def convert_openai_to_anthropic(resp, model="claude-proxy"):
    if "choices" not in resp or not resp["choices"]:
        return {"id": f"msg_{uuid.uuid4().hex[:24]}", "type": "message", "role": "assistant", "content": [{"type": "text", "text": "No response"}], "model": model, "stop_reason": "end_turn", "usage": {"input_tokens": 0, "output_tokens": 0}}

    ch = resp["choices"][0]
    msg = ch.get("message", {})
    fr = ch.get("finish_reason", "stop")
    sm = {"stop": "end_turn", "length": "max_tokens", "tool_calls": "tool_use", "function_call": "tool_use"}

    content = []
    if msg.get("content"):
        content.append({"type": "text", "text": msg["content"]})
    for tc in msg.get("tool_calls") or []:
        fn = tc.get("function", {})
        try:
            args = json.loads(fn.get("arguments", "{}"))
        except:
            args = {}
        content.append({"type": "tool_use", "id": tc.get("id", f"toolu_{uuid.uuid4().hex[:24]}"), "name": fn.get("name", "unknown"), "input": args})
    if not content:
        content = [{"type": "text", "text": ""}]

    u = resp.get("usage", {})
    return {"id": resp.get("id", f"msg_{uuid.uuid4().hex[:24]}"), "type": "message", "role": "assistant", "content": content, "model": model, "stop_reason": sm.get(fr, "end_turn"), "stop_sequence": None, "usage": {"input_tokens": u.get("prompt_tokens", 0), "output_tokens": u.get("completion_tokens", 0)}}


# ============================================================
# 流式 Transform: OpenAI SSE chunks → Anthropic SSE events
# ============================================================
def convert_chunk(chunk, state):
    events = []
    choices = chunk.get("choices", [])
    if not choices:
        return events

    delta = choices[0].get("delta", {})
    fr = choices[0].get("finish_reason")

    # 第一次输出 content
    content = delta.get("content")
    if content:
        if not state["started"]:
            events.append({"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": content}})
            state["started"] = True
        else:
            events.append({"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": content}})

    # tool_calls delta (OpenAI 渐进式)
    tool_calls = delta.get("tool_calls")
    if tool_calls:
        for tc in tool_calls:
            idx = tc.get("index", 0)
            fn = tc.get("function", {})
            fname = fn.get("name", "")
            fargs = fn.get("arguments", "")

            if idx not in state["tools"]:
                state["tools"][idx] = {"id": tc.get("id", f"toolu_{uuid.uuid4().hex[:24]}"), "name": fname, "arguments": ""}
                events.append({"type": "content_block_start", "index": len(state["tools"]), "content_block": {"type": "tool_use", "id": state["tools"][idx]["id"], "name": fname, "input": {}}})

            if fargs:
                state["tools"][idx]["arguments"] += fargs
                events.append({"type": "content_block_delta", "index": len(state["tools"]), "delta": {"type": "input_json_delta", "partial_json": fargs}})

    # finish_reason → stop_reason
    if fr:
        sm = {"stop": "end_turn", "length": "max_tokens", "tool_calls": "tool_use"}
        state["stop"] = sm.get(fr, "end_turn")

    return events


# ============================================================
# API 处理器
# ============================================================
async def handle_health(r):
    return web.json_response({"status": "ok", "relay": RELAY_BASE_URL, "model": RELAY_MODEL})

async def handle_models(r):
    return web.json_response({"object": "list", "data": [{"id": RELAY_MODEL, "object": "model", "created": int(time.time()), "owned_by": "proxy"}, {"id": "claude-sonnet-4-20250514", "object": "model", "created": int(time.time()), "owned_by": "proxy"}]})

async def handle_messages(request):
    try:
        body = await request.json()
    except Exception as e:
        return web.json_response({"type": "error", "error": {"type": "invalid_request_error", "message": str(e)}}, status=400)

    model = body.get("model", "claude-sonnet-4-20250514")
    stream = body.get("stream", False)
    openai_body = convert_anthropic_to_openai(body)
    # 始终以非流式请求上游（许多中转站不支持流式或流式格式不标准）
    openai_body["stream"] = False
    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {RELAY_API_KEY}"}
    url = f"{RELAY_BASE_URL}/chat/completions"

    try:
        session = aiohttp.ClientSession()
        resp = await session.post(url, json=openai_body, headers=headers, timeout=aiohttp.ClientTimeout(total=300))
        if stream:
            return await handle_stream_from_normal(session, resp, model, request)
        return await handle_normal(session, resp, model)
    except Exception as e:
        return web.json_response({"type": "error", "error": {"type": "api_error", "message": str(e)}}, status=502)

async def handle_normal(session, resp, model):
    try:
        data = await resp.json()
    except:
        t = await resp.text()
        await session.close()
        return web.json_response({"type": "error", "error": {"type": "api_error", "message": t[:200]}}, status=502)
    await session.close()
    if resp.status != 200:
        return web.json_response({"type": "error", "error": {"type": "api_error", "message": data.get("error", {}).get("message", str(data))}}, status=resp.status)
    return web.json_response(convert_openai_to_anthropic(data, model))

async def handle_stream_from_normal(session, resp, model, request):
    """将上游非流式响应转换为 Anthropic SSE 流式格式返回。"""
    try:
        data = await resp.json()
    except:
        t = await resp.text()
        await session.close()
        return web.json_response({"type": "error", "error": {"type": "api_error", "message": t[:200]}}, status=502)
    await session.close()

    if resp.status != 200:
        msg = data.get("error", {}).get("message", str(data)) if isinstance(data, dict) else str(data)
        return web.json_response({"type": "error", "error": {"type": "api_error", "message": msg}}, status=resp.status)

    # 解析 OpenAI 响应
    choices = data.get("choices", [])
    u = data.get("usage", {})
    in_tok = u.get("prompt_tokens", 0)
    out_tok = u.get("completion_tokens", 0)

    msg_content = ""
    tool_calls = []
    finish_reason = "stop"
    if choices:
        ch = choices[0]
        msg = ch.get("message", {})
        msg_content = msg.get("content", "") or ""
        tool_calls = msg.get("tool_calls", []) or []
        finish_reason = ch.get("finish_reason", "stop")

    sm = {"stop": "end_turn", "length": "max_tokens", "tool_calls": "tool_use", "function_call": "tool_use"}
    stop_reason = sm.get(finish_reason, "end_turn")

    sr = web.StreamResponse(status=200, headers={"Content-Type": "text/event-stream", "Cache-Control": "no-cache", "Connection": "keep-alive"})
    await sr.prepare(request)

    msg_id = f"msg_{uuid.uuid4().hex[:24]}"

    # message_start
    await sse(sr, {"type": "message_start", "message": {"id": msg_id, "type": "message", "role": "assistant", "content": [], "model": model, "stop_reason": None, "usage": {"input_tokens": in_tok, "output_tokens": 0}}})

    # 文本内容
    if msg_content:
        await sse(sr, {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": msg_content}})
        await sse(sr, {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": msg_content}})
        await sse(sr, {"type": "content_block_stop", "index": 0})

    # 工具调用
    for i, tc in enumerate(tool_calls):
        fn = tc.get("function", {})
        try:
            args = json.loads(fn.get("arguments", "{}"))
        except:
            args = {}
        idx = i + (1 if msg_content else 0)
        tool_id = tc.get("id", f"toolu_{uuid.uuid4().hex[:24]}")
        await sse(sr, {"type": "content_block_start", "index": idx, "content_block": {"type": "tool_use", "id": tool_id, "name": fn.get("name", "unknown"), "input": {}}})
        await sse(sr, {"type": "content_block_delta", "index": idx, "delta": {"type": "input_json_delta", "partial_json": json.dumps(args, ensure_ascii=False)}})
        await sse(sr, {"type": "content_block_stop", "index": idx})

    # 结束
    await sse(sr, {"type": "message_delta", "delta": {"stop_reason": stop_reason, "stop_sequence": None}, "usage": {"output_tokens": out_tok}})
    await sse(sr, {"type": "message_stop"})
    await sr.write_eof()
    return sr

async def handle_stream(session, resp, model, request):
    if resp.status != 200:
        t = await resp.text()
        await session.close()
        return web.json_response({"type": "error", "error": {"type": "api_error", "message": t[:200]}}, status=resp.status)

    sr = web.StreamResponse(status=200, headers={"Content-Type": "text/event-stream", "Cache-Control": "no-cache", "Connection": "keep-alive"})
    await sr.prepare(request)

    msg_id = f"msg_{uuid.uuid4().hex[:24]}"
    state = {"started": False, "closed": False, "tools": {}, "stop": "end_turn", "in_tok": 0, "out_tok": 0}

    await sse(sr, {"type": "message_start", "message": {"id": msg_id, "type": "message", "role": "assistant", "content": [], "model": model, "stop_reason": None, "usage": {"input_tokens": 0, "output_tokens": 0}}})

    try:
        buf = ""
        async for chunk in resp.content.iter_any():
            buf += chunk.decode("utf-8", errors="replace")
            while "\n" in buf:
                line, buf = buf.split("\n", 1)
                line = line.strip()
                if not line.startswith("data: "):
                    continue
                ds = line[6:]
                if ds == "[DONE]":
                    continue
                try:
                    cd = json.loads(ds)
                except:
                    continue
                u = cd.get("usage", {})
                if u.get("prompt_tokens"):
                    state["in_tok"] = u["prompt_tokens"]
                if u.get("completion_tokens"):
                    state["out_tok"] = u["completion_tokens"]
                for ev in convert_chunk(cd, state):
                    await sse(sr, ev)
    except Exception as e:
        if DEBUG:
            print(f"[ERR] {e}")

    await sse(sr, {"type": "message_delta", "delta": {"stop_reason": state["stop"], "stop_sequence": None}, "usage": {"output_tokens": state["out_tok"]}})
    await sse(sr, {"type": "message_stop"})
    await sr.write_eof()
    await session.close()
    return sr

async def sse(resp, data):
    await resp.write(f"data: {json.dumps(data)}\n\n".encode("utf-8"))

# ============================================================
# 启动
# ============================================================
def create_app():
    app = web.Application(client_max_size=100*1024*1024)
    app.router.add_get("/v1/models", handle_models)
    app.router.add_post("/v1/messages", handle_messages)
    app.router.add_get("/models", handle_models)
    app.router.add_post("/messages", handle_messages)
    app.router.add_get("/health", handle_health)
    app.router.add_get("/", handle_health)
    return app

async def check_relay_health():
    """启动时检查中转站是否可达。"""
    headers = {"Authorization": f"Bearer {RELAY_API_KEY}"}
    url = RELAY_BASE_URL.rstrip("/v1").rstrip("/") + "/models"
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, headers=headers, timeout=aiohttp.ClientTimeout(total=10)) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    models = [m["id"] for m in data.get("data", []) if "id" in m]
                    if RELAY_MODEL in models:
                        print(f"  [OK] 中转站连接正常，模型 {RELAY_MODEL} 已确认")
                    else:
                        print(f"  [!] 中转站连接正常，但 {RELAY_MODEL} 未在模型列表中")
                        if models:
                            print(f"      可用模型示例: {', '.join(models[:5])}")
                else:
                    print(f"  [!] 中转站访问异常: HTTP {resp.status}")
    except Exception as e:
        print(f"  [!] 中转站连接失败: {e}")
        print(f"  [!] 中转站地址: {RELAY_BASE_URL}")
        print(f"  [!] 请检查 config.env 中的 RELAY_BASE_URL 和 RELAY_API_KEY")


def main():
    print("=" * 60)
    print("  Claude Code 中转代理服务器")
    print("=" * 60)
    print(f"  代理地址: http://127.0.0.1:{PROXY_PORT}")
    print(f"  中转站:   {RELAY_BASE_URL}")
    print(f"  模型:     {RELAY_MODEL}")
    print("-" * 60)
    if RELAY_API_KEY:
        asyncio.run(check_relay_health())
    else:
        print("  [!] RELAY_API_KEY 未配置，跳过健康检查")
    print("-" * 60)
    print()
    print("使用方法:")
    print(f"  set ANTHROPIC_BASE_URL=http://127.0.0.1:{PROXY_PORT}")
    print(f"  set ANTHROPIC_API_KEY=dummy")
    print(f"  claude")
    print()
    print("Ctrl+C 停止")
    print("-" * 60)
    web.run_app(create_app(), host="127.0.0.1", port=PROXY_PORT, print=lambda _: None)

if __name__ == "__main__":
    main()
