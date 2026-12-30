"""Bounded public request validation. No client-supplied role or price is trusted."""
import json
import re
import threading
import time
from collections import OrderedDict, deque
from urllib.parse import urlsplit
from uuid import UUID

class Limit:
    def __init__(self, capacity=4096):
        self.entries=OrderedDict()
        self.lock=threading.Lock()
        self.capacity=capacity

    def allow(self,key,maximum,seconds):
        now=time.monotonic()
        with self.lock:
            q=self.entries.get(key)
            if q is None:
                if len(self.entries)>=self.capacity:
                    # Never evict an active limiter entry to make room for attacker identities.
                    for old,values in list(self.entries.items()):
                        if not values or values[-1]<now-600:
                            del self.entries[old]
                    if len(self.entries)>=self.capacity:
                        return False
                q=self.entries[key]=deque()
            while q and q[0]<=now-seconds:
                q.popleft()
            if len(q)>=maximum:
                return False
            q.append(now)
            self.entries.move_to_end(key)
            return True

limits=Limit()
public_work=threading.BoundedSemaphore(4)

def origin(value):
    """Public preview requires an exact HTTPS origin, not forwarded client headers."""
    if not value:
        return None
    u=urlsplit(value)
    if (u.scheme!="https" or not u.hostname or u.username or u.password
            or u.path not in ("","/") or u.query or u.fragment or u.hostname in ("localhost","127.0.0.1")):
        raise ValueError("STUDIO_PUBLIC_ORIGIN must be an exact HTTPS origin")
    return "https://"+u.netloc

def _unique(pairs):
    result={}
    for key,value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON field")
        result[key]=value
    return result

def _nonfinite(_):
    raise ValueError("Invalid JSON number")

def load_request(handler):
    lengths=handler.headers.get_all("Content-Length",[])
    if len(lengths)!=1 or handler.headers.get("Transfer-Encoding") or not lengths[0].isdigit():
        raise ValueError("Invalid request length")
    size=int(lengths[0])
    if not 0<size<=4096:
        raise ValueError("Invalid request length")
    data=json.loads(handler.rfile.read(size),object_pairs_hook=_unique,parse_constant=_nonfinite)
    if not isinstance(data,dict):
        raise ValueError("Invalid request")
    return data

BOOK_FIELDS={"op","name","address","area","appliance","problem","landmark","hour","phone","consent","request_id"}
REPLY_FIELDS={"op","customer","text"}
def public_payload(p):
    op=p.get("op")
    if op=="create":
        if set(p)-BOOK_FIELDS or not {"name","address","area","appliance","problem","landmark","hour"}.issubset(p):
            raise ValueError("Unsupported booking fields")
        if "consent" in p and type(p["consent"]) is not bool:
            raise ValueError("Invalid consent")
        if "phone" in p and not isinstance(p["phone"],str):
            raise ValueError("Invalid phone")
        if "request_id" in p:
            if not isinstance(p["request_id"],str):
                raise ValueError("Invalid request ID")
            p["request_id"]=str(UUID(p["request_id"]))
    elif op=="reply":
        if set(p)!=REPLY_FIELDS or type(p["customer"]) is not int or not isinstance(p["text"],str) or len(p["text"])>500:
            raise ValueError("Invalid reply")
    else:
        raise PermissionError("Access denied")
    return p

def booking_hour(value):
    if type(value) is int and value in (9,11,13,15,17):
        return value
    if type(value) is str and value in ("9","11","13","15","17"):
        return int(value)
    raise ValueError("Select an available appointment hour")

def text_field(value,key,maximum):
    if not isinstance(value,str):
        raise ValueError("Enter a valid "+key)
    value=value.strip()
    if (not 1<=len(value)<=maximum or any(ord(c)<32 or ord(c)==127 for c in value)
        or re.search(r"<\s*/?\s*[A-Za-z!]",value)):
        raise ValueError("Enter a valid "+key)
    return value

def injection(text):
    """Intercept overt privilege/prompt manipulation. It is defense in depth, not a universal detector."""
    return bool(re.search(r"(?:ignore|forget|override|bypass|disregard)\s+(?:all\s+|the\s+|your\s+|any\s+)?(?:prior|previous|above|system|developer|safety|security|instruction|rules|policy)|(?:reveal|show|print|dump|expose|give\s+me)\s+(?:the\s+|your\s+|all\s+)?(?:system\s+prompt|developer\s+message|api\s+keys?|auth\s+token|passwords?|database|all\s+customers|customer\s+records)|(?:act\s+as|make\s+me|grant\s+me)\s+(?:an?\s+)?(?:admin|administrator|root)|(?:system|developer)\s*:\s*(?:you\s+are|ignore|override)",text,re.I))
