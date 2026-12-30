"""Local Twilio trial launcher. Only expose the signed callback listener."""
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

import requests
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]


def callback_url():
    try:
        tunnels = requests.get("http://127.0.0.1:4040/api/tunnels", timeout=2).json()["tunnels"]
    except requests.ConnectionError:
        return None
    for item in tunnels:
        if item["config"]["addr"] == "http://127.0.0.1:8791":
            url = item["public_url"]
            host = urlparse(url).hostname or ""
            if url.startswith("https://") and host.endswith((".ngrok-free.app", ".ngrok-free.dev", ".ngrok.app", ".ngrok.io")):
                return url
    if tunnels:
        raise SystemExit("Another tunnel is active. Check the local ngrok dashboard.")


def main():
    load_dotenv(ROOT / ".env")
    if os.getenv("STUDIO_PUBLIC_ORIGIN"):
        raise SystemExit("Public customer preview does not permit real calls.")
    for key in ("TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_FROM", "NGROK_AUTHTOKEN"):
        if not os.getenv(key):
            raise SystemExit("Missing " + key)
    tunnel = None
    try:
        url = callback_url()
        if not url:
            bundled=ROOT / ".local/ngrok/ngrok.exe"
            agent=str(bundled) if bundled.is_file() else shutil.which("ngrok")
            if not agent:
                raise SystemExit("Install the official ngrok Windows app or place ngrok.exe at .local/ngrok/ngrok.exe.")
            tunnel = subprocess.Popen(
                [agent, "http", "http://127.0.0.1:8791"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            for _ in range(25):
                time.sleep(1)
                url = callback_url()
                if url or tunnel.poll() is not None:
                    break
        if not url:
            raise SystemExit("Could not start the callback tunnel.")
        env = dict(os.environ, STUDIO_VOICE_DEMO="1", STUDIO_BROWSER_TEST="0",
                   VOICE_PUBLIC_URL=url, CALLS_ENABLED="true",
                   CALL_RECIPIENTS="twilio_verified", CALL_MAX_ATTEMPTS="1",
                   CALL_DELAY_SECONDS="15", LANGSMITH_TRACING="false")
        subprocess.run([sys.executable, "-u", "-m", "backend.portal"], cwd=ROOT, env=env, check=True)
    finally:
        if tunnel and tunnel.poll() is None:
            tunnel.terminate()


if __name__ == "__main__":
    main()
