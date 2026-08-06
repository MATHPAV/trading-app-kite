#!/usr/bin/env python3
"""
Zerodha Kite Connect — Automated Token Generator

This script automates the OAuth flow to get a fresh Kite token.

USAGE:
    python get_kite_token.py

REQUIREMENTS:
    - .env file with KITE_API_KEY and KITE_API_SECRET
    - Python 3.8+
    - pip install python-dotenv requests

FLOW:
    1. Reads API credentials from .env
    2. Starts local callback server (localhost:8000)
    3. Opens Zerodha login page in browser
    4. You authorize once (click accept)
    5. Script receives authorization code
    6. Exchanges code for access token via API
    7. Updates .env with new token
    8. Ready to use!

TOKEN VALIDITY:
    - Generated daily
    - Expires at midnight (IST)
    - Run this script every morning before trading

"""

import hashlib
import requests
import webbrowser
import json
import time
import threading
from pathlib import Path
from urllib.parse import urlparse, parse_qs
from http.server import HTTPServer, BaseHTTPRequestHandler
from typing import Optional

# ═════════════════════════════════════════════════════════════════
# CONFIGURATION
# ═════════════════════════════════════════════════════════════════

KITE_CONNECT_URL = "https://kite.zerodha.com"
KITE_API_URL = "https://api.kite.trade"
CALLBACK_HOST = "localhost"
CALLBACK_PORT = 8000
CALLBACK_URL = f"http://{CALLBACK_HOST}:{CALLBACK_PORT}/callback"
MAX_WAIT_SECONDS = 90

# ═════════════════════════════════════════════════════════════════
# GLOBAL STATE
# ═════════════════════════════════════════════════════════════════

authorization_code: Optional[str] = None
http_server: Optional[HTTPServer] = None


# ═════════════════════════════════════════════════════════════════
# HTTP CALLBACK HANDLER
# ═════════════════════════════════════════════════════════════════

class OAuthCallbackHandler(BaseHTTPRequestHandler):
    """
    Handles the OAuth callback redirect from Zerodha.
    
    When user authorizes, Zerodha redirects to:
    http://localhost:8000/callback?request_token=XXXXXXXXXXXX
    
    This handler extracts the request_token.
    """

    def do_GET(self):
        """Handle GET request from Zerodha redirect"""
        global authorization_code

        try:
            # Parse the query string
            query = urlparse(self.path).query
            params = parse_qs(query)
            authorization_code = params.get("request_token", [None])[0]

            # Send success response
            self.send_response(200)
            self.send_header("Content-type", "text/html; charset=utf-8")
            self.end_headers()

            if authorization_code:
                html = """
                <html>
                <head>
                    <style>
                        body { 
                            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
                            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
                            display: flex; align-items: center; justify-content: center;
                            height: 100vh; margin: 0;
                        }
                        .card {
                            background: white; padding: 40px; border-radius: 12px;
                            box-shadow: 0 10px 40px rgba(0,0,0,0.2); text-align: center;
                            max-width: 400px;
                        }
                        h1 { color: #27ae60; margin: 0; }
                        p { color: #555; font-size: 16px; margin: 10px 0 0 0; }
                    </style>
                </head>
                <body>
                    <div class="card">
                        <h1>✅ Authorization Successful!</h1>
                        <p>Your authorization code has been received.</p>
                        <p style="margin-top: 20px; font-size: 14px; color: #999;">
                            You can now close this window. The script will continue automatically.
                        </p>
                    </div>
                </body>
                </html>
                """
            else:
                html = """
                <html>
                <head>
                    <style>
                        body { 
                            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
                            background: linear-gradient(135deg, #f093fb 0%, #f5576c 100%);
                            display: flex; align-items: center; justify-content: center;
                            height: 100vh; margin: 0;
                        }
                        .card {
                            background: white; padding: 40px; border-radius: 12px;
                            box-shadow: 0 10px 40px rgba(0,0,0,0.2); text-align: center;
                            max-width: 400px;
                        }
                        h1 { color: #e74c3c; margin: 0; }
                        p { color: #555; font-size: 16px; margin: 10px 0 0 0; }
                    </style>
                </head>
                <body>
                    <div class="card">
                        <h1>❌ Authorization Failed!</h1>
                        <p>No authorization code received.</p>
                        <p style="margin-top: 20px; font-size: 14px; color: #999;">
                            Please try again or check your browser console for errors.
                        </p>
                    </div>
                </body>
                </html>
                """

            self.wfile.write(html.encode())

        except Exception as e:
            self.send_error(500, str(e))

    def log_message(self, format, *args):
        """Suppress default HTTP server logs"""
        pass


# ═════════════════════════════════════════════════════════════════
# HELPER FUNCTIONS
# ═════════════════════════════════════════════════════════════════

def load_env_file(path: Path = Path(".env")) -> dict:
    """Load environment variables from .env file"""
    env_vars = {}
    if path.exists():
        with open(path, "r") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, value = line.split("=", 1)
                    env_vars[key.strip()] = value.strip()
    return env_vars


def save_env_file(env_vars: dict, path: Path = Path(".env")):
    """Save environment variables to .env file"""
    lines = []
    for key, value in sorted(env_vars.items()):
        lines.append(f"{key}={value}")
    
    with open(path, "w") as f:
        f.write("\n".join(lines) + "\n")


def start_callback_server() -> HTTPServer:
    """Start local HTTP server for OAuth callback"""
    server = HTTPServer((CALLBACK_HOST, CALLBACK_PORT), OAuthCallbackHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server


def stop_callback_server(server: HTTPServer):
    """Stop the HTTP server"""
    if server:
        server.shutdown()


def generate_login_url(api_key: str) -> str:
    """Generate Zerodha login URL"""
    return f"{KITE_CONNECT_URL}/connect/login?api_key={api_key}&v=3"


def exchange_code_for_token(
    api_key: str, api_secret: str, request_token: str
) -> dict:
    """Exchange authorization code for access token"""
    
    # Generate checksum
    message = f"{api_key}{request_token}{api_secret}"
    checksum = hashlib.sha256(message.encode()).hexdigest()
    
    # Make request
    payload = {
        "api_key": api_key,
        "request_token": request_token,
        "checksum": checksum,
    }
    
    response = requests.post(f"{KITE_API_URL}/session/token", data=payload, timeout=10)
    response.raise_for_status()
    
    return response.json()


def format_duration(seconds: int) -> str:
    """Format seconds as MM:SS"""
    minutes, secs = divmod(seconds, 60)
    return f"{minutes:02d}:{secs:02d}"


# ═════════════════════════════════════════════════════════════════
# MAIN FLOW
# ═════════════════════════════════════════════════════════════════

def main():
    """Main token generation flow"""
    
    global authorization_code, http_server
    
    print("\n" + "=" * 70)
    print("🔐 Zerodha Kite Connect — Token Generator")
    print("=" * 70 + "\n")
    
    try:
        # ═══════════════════════════════════════════════════════════
        # STEP 1: Load credentials from .env
        # ═══════════════════════════════════════════════════════════
        
        print("1️⃣  Loading credentials from .env...")
        env_vars = load_env_file()
        
        api_key = env_vars.get("KITE_API_KEY")
        api_secret = env_vars.get("KITE_API_SECRET")
        
        if not api_key or not api_secret:
            print("   ❌ Error: KITE_API_KEY and/or KITE_API_SECRET not found in .env\n")
            print("   Fix: Add these to .env:")
            print("   KITE_API_KEY=your_key_from_console.zerodha.com")
            print("   KITE_API_SECRET=your_secret_from_console.zerodha.com\n")
            return False
        
        print(f"   ✅ API Key loaded: {api_key[:10]}...")
        print(f"   ✅ API Secret loaded: {api_secret[:10]}...\n")
        
        # ═══════════════════════════════════════════════════════════
        # STEP 2: Start callback server
        # ═══════════════════════════════════════════════════════════
        
        print("2️⃣  Starting authorization callback server...")
        http_server = start_callback_server()
        time.sleep(0.5)
        print(f"   ✅ Server listening on {CALLBACK_URL}\n")
        
        # ═══════════════════════════════════════════════════════════
        # STEP 3: Generate and open login URL
        # ═══════════════════════════════════════════════════════════
        
        print("3️⃣  Opening Zerodha login page...")
        login_url = generate_login_url(api_key)
        
        try:
            webbrowser.open(login_url)
            print("   ✅ Browser opened\n")
        except Exception as e:
            print(f"   ⚠️  Could not open browser: {e}")
            print(f"   📋 Copy and paste this URL manually:\n   {login_url}\n")
        
        # ═══════════════════════════════════════════════════════════
        # STEP 4: Wait for authorization
        # ═══════════════════════════════════════════════════════════
        
        print("4️⃣  Waiting for authorization...")
        print("    (Complete the login in your browser and click 'Accept')\n")
        
        elapsed = 0
        while authorization_code is None and elapsed < MAX_WAIT_SECONDS:
            time.sleep(1)
            elapsed += 1
            remaining = MAX_WAIT_SECONDS - elapsed
            print(
                f"   ⏳ Waiting... ({format_duration(remaining)} remaining)  ",
                end="\r",
            )
        
        print(" " * 60 + "\r", end="")  # Clear line
        
        if not authorization_code:
            print("   ❌ Timeout: No authorization received\n")
            return False
        
        print(f"   ✅ Authorization received: {authorization_code[:20]}...\n")
        
        # ═══════════════════════════════════════════════════════════
        # STEP 5: Exchange code for access token
        # ═══════════════════════════════════════════════════════════
        
        print("5️⃣  Exchanging authorization code for access token...")
        
        try:
            response = exchange_code_for_token(api_key, api_secret, authorization_code)
            
            if response.get("status") != "success":
                print(f"   ❌ API Error: {response.get('message')}\n")
                return False
            
            data = response.get("data", {})
            access_token = data.get("access_token")
            user_id = data.get("user_id")
            
            if not access_token or not user_id:
                print(f"   ❌ Invalid response: {response}\n")
                return False
            
            print(f"   ✅ Token received: {access_token[:20]}...")
            print(f"   ✅ User ID: {user_id}\n")
            
        except requests.RequestException as e:
            print(f"   ❌ API Error: {e}\n")
            return False
        
        # ═══════════════════════════════════════════════════════════
        # STEP 6: Update .env file
        # ═══════════════════════════════════════════════════════════
        
        print("6️⃣  Updating .env file...")
        
        env_vars["KITE_ACCESS_TOKEN"] = access_token
        env_vars["KITE_USER_ID"] = user_id
        
        save_env_file(env_vars)
        print("   ✅ .env updated\n")
        
        # ═══════════════════════════════════════════════════════════
        # SUCCESS
        # ═══════════════════════════════════════════════════════════
        
        print("=" * 70)
        print("✅ SUCCESS — Token Generated!")
        print("=" * 70)
        print(f"\n📌 Token Details:")
        print(f"   Access Token: {access_token[:30]}...")
        print(f"   User ID: {user_id}")
        print(f"   Valid until: Midnight (IST)")
        print(f"\n📁 Updated: .env")
        print(f"\n🚀 Ready to use! Run:")
        print(f"   streamlit run ui/app.py\n")
        
        return True
        
    except Exception as e:
        print(f"\n❌ Error: {e}\n")
        return False
        
    finally:
        if http_server:
            stop_callback_server(http_server)


if __name__ == "__main__":
    import sys
    
    success = main()
    sys.exit(0 if success else 1)
