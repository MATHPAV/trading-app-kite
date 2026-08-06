"""
Manual Kite token exchange.

Usage:
1. Open browser: https://kite.zerodha.com/connect/login?v=3&api_key=YOUR_API_KEY
2. Login and copy the request_token from the redirect URL
3. Paste it below and run: python manual_token.py
"""

import hashlib
import os

import requests
from dotenv import load_dotenv

load_dotenv()

API_KEY = os.getenv("KITE_API_KEY")
API_SECRET = os.getenv("KITE_API_SECRET")
REQUEST_TOKEN = "Pb2IwUJybgpZQ6iRjqyYsdtlbvi86l1d"  # ← Replace with copied token

h = hashlib.sha256(f"{API_KEY}{REQUEST_TOKEN}{API_SECRET}".encode()).hexdigest()
payload = {"api_key": API_KEY, "request_token": REQUEST_TOKEN, "checksum": h}

response = requests.post("https://api.kite.trade/session/token", data=payload)
data = response.json()

if data.get("status") == "success":
    token = data["data"]["access_token"]
    user_id = data["data"]["user_id"]
    print(f"✅ Token: {token}")
    print(f"✅ User ID: {user_id}")
    with open(".env", "a") as f:
        f.write(f"\nKITE_ACCESS_TOKEN={token}\nKITE_USER_ID={user_id}")
    print("✅ .env updated!")
else:
    print(f"❌ Error: {data}")
