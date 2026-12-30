"""Start a private local agent for the public Twilio callback listener only."""
from pathlib import Path
import os, subprocess, time, requests
from dotenv import dotenv_values, set_key

root = Path(__file__).resolve().parents[1]
env = root / ".env"
binary = root / ".local/ngrok/ngrok.exe"
token = dotenv_values(env).get("NGROK_AUTHTOKEN") or os.getenv("NGROK_AUTHTOKEN")
if not token:
    raise SystemExit("Save NGROK_AUTHTOKEN in .env first.")
session = requests.Session()
session.trust_env = False
api = "http://127.0.0.1:4040/api/tunnels"
try:
    session.get(api, timeout=1)
except requests.ConnectionError:
    pass
else:
    raise SystemExit("Port 4040 already in use. Check the existing ngrok agent.")
child = subprocess.Popen([str(binary), "http", "http://127.0.0.1:8791", "--inspect=false"],
    env={**os.environ, "NGROK_AUTHTOKEN": token}, creationflags=subprocess.CREATE_NO_WINDOW)
try:
    for _ in range(40):
        time.sleep(.5)
        if child.poll() is not None:
            raise SystemExit("ngrok stopped. Check your token and account status.")
        try:
            entries = session.get(api, timeout=1).json()["tunnels"]
        except requests.RequestException:
            continue
        urls = [t["public_url"] for t in entries if t["public_url"].startswith("https://")
                and t["config"]["addr"] == "http://127.0.0.1:8791"]
        if len(urls)==1:
            set_key(str(env),"VOICE_PUBLIC_URL",urls[0],quote_mode="never")
            print("Voice tunnel ready. URL saved in .env. Keep this process open.",flush=True)
            child.wait()
            break
    else:
        raise SystemExit("No matching voice tunnel within 20 seconds.")
finally:
    if child.poll() is None:
        child.terminate()
