import hashlib, requests, os
from dotenv import load_dotenv

load_dotenv()

API_KEY = os.getenv("KITE_API_KEY")
API_SECRET = os.getenv("KITE_API_SECRET")
REQUEST_TOKEN = "PASTE_REQUEST_TOKEN_HERE"

h = hashlib.sha256(f"{API_KEY}{REQUEST_TOKEN}{API_SECRET}".encode()).hexdigest()
r = requests.post("https://api.kite.trade/session/token", data={"api_key": API_KEY, "request_token": REQUEST_TOKEN, "checksum": h}).json()

if r.get("status") == "success":
    print(f"KITE_ACCESS_TOKEN={r['data']['access_token']}")
    print(f"KITE_USER_ID={r['data']['user_id']}")
else:
    print(f"Error: {r.get('message')}")
