"""Loopback-only mock desk. One shared workspace, no real phone channel."""
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock
from concurrent.futures import ThreadPoolExecutor,ProcessPoolExecutor,TimeoutError
from time import monotonic
from .reliability import event
from .scenarios import run_case
from .language import MODEL
from uuid import UUID
from dotenv import load_dotenv

load_dotenv()
from . import store,lab
from .graph import graph, MENU

ISOLATED=os.getenv("REPAIR_ACCEPTANCE")=="1"
from datetime import date,timedelta
from zoneinfo import ZoneInfo
from datetime import datetime
today=date.fromisoformat(os.environ.get("REPAIR_TODAY") or datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat())
service_date=today+timedelta(days=1)
store.schema=("acceptance_web_" if ISOLATED else "desk_")+service_date.strftime("%Y%m%d")
store.logs=store.mongo[store.schema].conversations
PORT=8784 if ISOLATED else 8765
HOST=f"127.0.0.1:{PORT}"
files={"/":("index.html","text/html"),"/desk.js":("desk.js","text/javascript"),"/desk.css":("desk.css","text/css")}
files.update({"/lab":("lab.html","text/html"),"/lab.css":("lab.css","text/css"),"/lab.js":("lab.js","text/javascript")})
guard=Lock()
active=set()
workers=ThreadPoolExecutor(max_workers=10)
cases=ProcessPoolExecutor(max_workers=1)
names=["Ananya Sen","Rohan Das","Neha Roy","Kabir Mehta","Isha Rao","Arjun Dey","Meera Shah","Nikhil Bose","Tara Singh","Sahil Ali","Diya Nair","Aditya Paul","Zoya Khan","Aman Joshi"]


def reset():
    store.reset()
    with store.transaction() as db:
        for i,name in enumerate(names,1):
            db.execute("UPDATE customers SET name=%s WHERE id=%s",(name,i))
    store.mongo[store.schema].requests.delete_many({})


def reserve(key):
    with guard:
        if key in active or "reset" in active or (key=="reset" and active):
            raise ValueError("busy")
        active.add(key)


def release(key):
    with guard:
        active.discard(key)

closed={"confirmed","cancelled","unanswered","urgent","handoff","stop"}


def snapshot():
    with store.transaction() as db:
        visits=db.execute("""SELECT v.customer,c.name,v.hour,t.name AS tech,v.status,c.opted_out,v.day
            FROM visits v JOIN customers c ON c.id=v.customer JOIN technicians t ON t.id=v.tech
            ORDER BY t.id,v.hour""").fetchall()
        queue=db.execute("""SELECT w.customer,c.name,c.appliance,c.area,w.status FROM waitlist w
            JOIN customers c ON c.id=w.customer ORDER BY w.requested""").fetchall()
        standby=db.execute("SELECT * FROM standby_events ORDER BY id").fetchall()
        tickets=db.execute("SELECT customer,priority,reason FROM tickets ORDER BY id DESC").fetchall()
    latest={}
    for item in store.logs.find().sort("$natural",1):
        item["mongo_id"]=str(item.pop("_id"))
        latest[item["customer"]]=item
    return dict(mock_today=str(today),explicit_date=bool(os.getenv("REPAIR_TODAY")),standby=standby,visits=visits,queue=queue,tickets=tickets,history=latest,menu=MENU,
                model=bool(os.getenv("GOOGLE_API_KEY")),provider=MODEL,
                results=json.loads((store.ROOT/"submission/results.json").read_text(encoding="utf8")))


def reply(payload):
    cid=payload.get("customer")
    text=payload.get("text")
    if type(cid)!=int or not isinstance(text,str) or len(text)>500:
        raise ValueError
    with store.transaction() as db:
        if not db.execute("""SELECT 1 FROM final_schedule JOIN customers ON id=customer
            WHERE customer=%s AND NOT opted_out AND day=service_day()""",(cid,)).fetchone():
            raise ValueError
    state=store.logs.find_one({"customer":cid},{"_id":0},sort=[("$natural",-1)])
    if state and state["status"] in closed:
        if state["status"]!="confirmed" or text not in ("3","2"):
            raise ValueError
    state=state or {"customer":cid,"transcript":[{"agent":MENU}],"human":False}
    request_id=str(UUID(payload["id"]))
    if payload.get("version")!=len(state["transcript"])-1:
        raise ValueError("stale")
    ledger=store.mongo[store.schema].requests
    entry=ledger.update_one({"_id":request_id},{"$setOnInsert":{"status":"working","customer":cid}},upsert=True)
    if entry.upserted_id is None:
        raise ValueError("duplicate")
    try:
        result=graph.invoke({**state,"text":text.strip(),"request_id":request_id},config={"run_name":f"Desk visit {cid}"})
    except Exception:
        ledger.update_one({"_id":request_id},{"$set":{"status":"check records"}})
        raise
    ledger.update_one({"_id":request_id},{"$set":{"status":result["status"]}})


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(5)

    def send(self,code,data,mime="application/json"):
        body=data if isinstance(data,bytes) else json.dumps(data,default=str).encode()
        self.send_response(code)
        self.send_header("Content-Type",mime+"; charset=utf-8")
        self.send_header("Cache-Control","no-store")
        self.send_header("Content-Security-Policy","default-src 'self'; script-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Permissions-Policy","camera=(), geolocation=(), microphone=(self)")
        if os.getenv("STUDIO_PUBLIC_ORIGIN"):
            self.send_header("Strict-Transport-Security","max-age=31536000")
        self.send_header("Content-Length",str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.headers.get("Host")!=HOST:
            return self.send(403,{})
        if self.path in files:
            name,mime=files[self.path]
            return self.send(200,(store.ROOT/"frontend"/name).read_bytes(),mime)
        if self.path=="/verified":
            from urllib.parse import urlparse
            path=store.ROOT/"acceptance/private-traces.json"
            links={}
            if path.is_file():
                for status,item in json.loads(path.read_text()).items():
                    url=urlparse(item["url"])
                    if url.scheme=="https" and url.hostname=="aws.smith.langchain.com" and status==item["status"]:
                        links[status]=item["url"]
            return self.send(200,links)
        if self.path.startswith("/receipt/"):
            try:
                rid=str(UUID(self.path.split("/")[-1]))
                row=store.mongo[store.schema].requests.find_one({"_id":rid},{"_id":0})
                return self.send(200,row or {"status":"not recorded"})
            except Exception:
                return self.send(503,{"status":"unknown"})
        if self.path not in ("/state","/operations"):
            return self.send(404,{})
        self.dispatch(False)

    def do_POST(self):
        if self.headers.get("Host")!=HOST or self.headers.get("Origin")!="http://"+HOST or self.headers.get("Content-Type")!="application/json":
            return self.send(403,{})
        if self.path not in ("/reply","/reset","/operations","/test"):
            return self.send(404,{})
        self.dispatch(True)

    def dispatch(self,write):
        start=monotonic()
        try:
            payload={}
            if write:
                size=int(self.headers.get("Content-Length","0"))
                if not 0<size<=4096:
                    raise ValueError
                payload=json.loads(self.rfile.read(size))
                if not isinstance(payload,dict):
                    raise ValueError
            if self.path=="/test":
                number=payload.get("case")
                if type(number)!=int or not 1<=number<=8:
                    raise ValueError
                reserve("test")
                future=cases.submit(run_case,number)
                future.add_done_callback(lambda _:release("test"))
            else:
                future=workers.submit(handle,self.path,write,payload)
            data=future.result(timeout=120 if self.path=="/test" else 17)
            code=200
        except (ValueError,KeyError):
            code,data=409,{"error":"This conversation changed or is busy. Refresh to see its current state."}
        except TimeoutError:
            code,data=504,{"error":"Request timed out. Check the latest status before sending again."}
        except Exception as exc:
            event("server_error",error=type(exc).__name__)
            code,data=503,{"error":"Service unavailable. Check the latest status before retrying."}
        event("http",path=self.path,code=code,ms=round((monotonic()-start)*1000))
        self.send(code,data)


def handle(path,write,payload):
    if path=="/operations":
        return lab.perform(payload) if write else lab.dashboard()
    if write:
        key="reset" if path=="/reset" else payload.get("customer")
        if key!="reset" and type(key)!=int:
            raise ValueError
        reserve(key)
        try:
            if path=="/reset" and payload=={"reset":True}:
                reset()
            elif path=="/reply":
                reply(payload)
            else:
                raise ValueError
        finally:
            release(key)
    return snapshot()


if __name__=="__main__":
    with store.transaction() as db:
        fresh=db.execute("SELECT to_regclass('visits') AS tbl").fetchone()["tbl"] is None
    if fresh:
        print(f"Initializing new mock workspace {store.schema} for {service_date}. Older desks remain unchanged.",flush=True)
        reset()
    with store.transaction() as db:
        db.execute((store.ROOT/"acceptance/standby.sql").read_text(encoding="utf-8-sig"))
    if not ISOLATED:
        lab.initialize()
    print("Open http://"+HOST,flush=True)
    ThreadingHTTPServer(("127.0.0.1",PORT),Handler).serve_forever()
