"""Inspect staged blobs only. Never open the working .env or print matching content."""
import re
from subprocess import check_output


def git(*args):
    return check_output(["git",*args])


paths=git("ls-files","-z").decode().strip("\0").split("\0")
patterns=[
    rb"AIza[\w-]{30,}",rb"ls(?:v2|pt|sv2)_[\w-]{16,}",rb"sk-[A-Za-z0-9_-]{24,}",
    rb"-----BEGIN [A-Z ]*PRIVATE KEY",rb"://[^/\s]+:[^/\s]+@",
    rb"(?im)^\s*(?:GOOGLE_API_KEY|LANGSMITH_API_KEY|GEMINI_API_KEY|PASSWORD)[ \t]*=[ \t]*[^\s#]+",
]
for path in paths:
    assert not set(path.split("/")).intersection({".env",".local",".venv","__pycache__"}),path
    data=git("show",":"+path)
    assert not any(re.search(p,data) for p in patterns),path
assert {"submission/flow.pdf","submission/integration.pdf","requirements.lock"}<=set(paths)
print(len(paths),"indexed files. No excluded paths or matching secret patterns.")
