#!/usr/bin/env python3
"""
自动登录 One API 获取 token
"""

import requests
import json

ONE_API_URL = "https://one-api-production-883e.up.railway.app"
USERNAME = "root"
PASSWORD = "Wj123321@#"

def login_and_get_token():
    # 尝试登录
    login_url = f"{ONE_API_URL}/api/user/login"
    data = {
        "username": USERNAME,
        "password": PASSWORD
    }
    
    session = requests.Session()
    
    print("正在登录 One API...")
    resp = session.post(login_url, json=data)
    print(f"登录响应: {resp.status_code}")
    print(resp.text[:500])
    
    if resp.status_code == 200:
        result = resp.json()
        if result.get("success"):
            token = result.get("data", {}).get("token")
            print(f"\n获取到 Token: {token}")
            return token
    
    return None

if __name__ == "__main__":
    token = login_and_get_token()
    if token:
        print(f"\n请在 config.env 中使用此 token: {token}")
    else:
        print("\n登录失败，请检查用户名密码")
