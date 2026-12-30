"""Local portal access. Run python -m backend.access EMAIL to rotate credentials."""
import getpass
import hashlib
import os
import re
import secrets
import sys
import threading
import time
from http.cookies import SimpleCookie
from pathlib import Path

from dotenv import set_key
from . import security

sessions = {}
attempts = []
mutex = threading.Lock()
ttl = 8 * 3600


def derive(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 600000).hex()


def configure_second(email):
    path = Path(__file__).resolve().parents[1] / ".env"
    password = getpass.getpass("New admin password: ")
    if not password or password != getpass.getpass("Repeat password: "):
        raise SystemExit("Passwords must match and cannot be blank.")
    salt = secrets.token_hex(16)
    set_key(path, "SECOND_ADMIN_HASH", salt + ":" + derive(password, salt))
    set_key(path, "SECOND_ADMIN_EMAIL", email.strip().lower())


def valid_credentials(email, password):
    if not isinstance(email,str) or not isinstance(password,str) or len(email)>254 or not 1<=len(password)<=256:
        return False
    email = email.strip().lower()
    credential = ""
    for prefix in ("ADMIN", "SECOND_ADMIN"):
        if email and email == os.getenv(prefix + "_EMAIL", "").strip().lower():
            credential = os.getenv(prefix + "_HASH", "")
            break
    salt, _, expected = credential.partition(":")
    result = derive(str(password), salt)
    return bool(salt and secrets.compare_digest(result, expected))


def configure(email):
    root = Path(__file__).resolve().parents[1]
    password = secrets.token_urlsafe(21)
    salt = secrets.token_hex(16)
    file = root / ".local" / "admin-password.txt"
    file.parent.mkdir(exist_ok=True)
    file.write_text(password, encoding="utf8")
    set_key(root / ".env", "ADMIN_EMAIL", email.strip().lower())
    set_key(root / ".env", "ADMIN_HASH", salt + ":" + derive(password, salt))


class Access:
    cookie = None

    def end_headers(self):
        if self.cookie:
            self.send_header("Set-Cookie", self.cookie)
            self.cookie = None
        super().end_headers()

    def key(self, role):
        return role + str(self.server.server_port)

    def token(self, role):
        cookies = SimpleCookie(self.headers.get("Cookie", ""))
        item = cookies.get(self.key(role))
        return item.value if item and re.fullmatch(r"[a-f0-9]{64}", item.value) else ""

    def issue(self, role, lifetime):
        token = secrets.token_hex(32)
        path = "/admin" if role == "admin" else "/"
        secure='; Secure' if os.getenv('STUDIO_PUBLIC_ORIGIN') else ''
        self.cookie = f"{self.key(role)}={token}; Path={path}; HttpOnly; SameSite=Strict; Max-Age={lifetime}{secure}"
        return token

    def owner(self):
        token = self.token("visitor") or self.issue("visitor", 30 * 86400)
        return hashlib.sha256(token.encode()).hexdigest()

    def authorized(self):
        with mutex:
            return sessions.get(self.token("admin"), 0) > time.monotonic()

    def signout(self):
        with mutex:
            sessions.pop(self.token("admin"), None)
        self.issue("admin", 0)
        self.send(200, {})

    def signin(self, data):
        now = time.monotonic()
        if (not security.limits.allow(("login",self.client_address[0]),6,60)
                or not security.limits.allow(("login-global",),30,60)):
            return self.send(429,{"error":"Please wait one minute before retrying."})
        if not valid_credentials(data.get("email", ""), data.get("password", "")):
            return self.send(401, {"error": "Email or password incorrect."})
        with mutex:
            for token in list(sessions):
                if sessions[token] <= now:
                    del sessions[token]
            sessions[self.issue("admin", ttl)] = now + ttl
        self.send(200, {})


if __name__ == "__main__":
    if sys.argv[1] == "--second":
        configure_second(sys.argv[2])
    else:
        configure(sys.argv[1])
