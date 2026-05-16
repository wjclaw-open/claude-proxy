import json

p = r'C:\Users\54073\.claude\settings.json'
with open(p, 'r', encoding='utf-8') as f:
    cfg = json.load(f)

cfg['env'] = {
    'ANTHROPIC_BASE_URL': 'http://127.0.0.1:8765',
    'ANTHROPIC_AUTH_TOKEN': 'dummy-proxy-key',
    'ANTHROPIC_MODEL': 'deepseek-ai/deepseek-v4-flash',
    'ANTHROPIC_DEFAULT_SONNET_MODEL': 'deepseek-ai/deepseek-v4-flash',
    'ANTHROPIC_DEFAULT_OPUS_MODEL': 'deepseek-ai/deepseek-v4-flash',
    'ANTHROPIC_DEFAULT_HAIKU_MODEL': 'deepseek-ai/deepseek-v4-flash'
}

with open(p, 'w', encoding='utf-8') as f:
    json.dump(cfg, f, indent=2, ensure_ascii=False)

print('[OK] settings.json updated - model: deepseek-ai/deepseek-v4-flash')
