"""Start with python -m backend.portal. Device-bound customer bookings and a private operations desk."""

import threading, time, json, os
from . import studio as st
from .studio import web, store, voice


def queue():
    while True:
        time.sleep(2)
        try:
            with st.lock:
                with store.transaction() as db:
                    row = db.execute("""SELECT w.customer,w.phone FROM work_orders w JOIN visits v USING(customer)
                        JOIN customers c ON c.id=w.customer WHERE due<=now() AND NOT hold AND NOT opted_out
                        AND v.status='pending' AND NOT EXISTS(SELECT FROM tickets WHERE customer=w.customer AND resolution IS NULL)
                        AND NOT EXISTS(SELECT FROM suppressed WHERE phone=w.phone)
                        ORDER BY due LIMIT 1 FOR UPDATE OF w SKIP LOCKED""").fetchone()
                    if not row:
                        continue
                    cid = row["customer"]
                    db.execute(
                        "UPDATE work_orders SET due=null,channel='Ringing' WHERE customer=%s",
                        (cid,),
                    )
                    st.log(
                        db,
                        cid,
                        "Confirmation call · "
                        + ("phone" if row["phone"] else "simulation"),
                    )
                if row["phone"]:
                    try:
                        sid = voice.dial(cid, row["phone"])
                        with store.transaction() as db:
                            db.execute(
                                "UPDATE work_orders SET sid=%s,next_turn=0 WHERE customer=%s",
                                (sid, cid),
                            )
                    except Exception as exc:
                        web.event("phone_failure",code=getattr(exc,"code",None),error=type(exc).__name__)
                        with store.transaction() as db:
                            st.ticket(
                                db,
                                cid,
                                "Phone delivery unavailable. Check provider before retrying.",
                            )
        except Exception as exc:
            web.event("queue_failure", error=type(exc).__name__)


from .access import Access
from . import security
PUBLIC_ORIGIN=security.origin(os.getenv('STUDIO_PUBLIC_ORIGIN',''))


def owned(owner):
    with store.transaction() as db:
        rows = db.execute("SELECT customer FROM work_orders WHERE owner_key=%s", (owner,))
        return {r["customer"] for r in rows}


def personal(owner):
    fields="customer day hour name address area appliance technician channel status phase blocked hold opted_out".split()
    with store.transaction() as db:
        rows=db.execute(st.query+" WHERE w.owner_key=%s ORDER BY hour,tech",(owner,)).fetchall()
        occupied={(row["tech"],row["hour"]) for row in db.execute("SELECT tech,hour FROM final_schedule WHERE day=service_day()")}
        team=db.execute("SELECT id,available,skills,areas FROM technicians").fetchall()
    jobs=[]
    for row in rows:
        job={k:row[k] for k in fields}
        job["details"]={k:(row["details"] or {}).get(k) for k in ("problem","landmark")}
        jobs.append(job)
    ids=[j["customer"] for j in jobs]
    slots={service:{area:[h for h in st.hours if any(
        t["available"] and service in t["skills"] and area in t["areas"]
        and (t["id"],h) not in occupied for t in team)] for area in st.areas} for service in st.services}
    history={}
    if ids:
        for item in store.logs.find({"customer":{"$in":ids}},{"_id":0,"customer":1,"transcript":1,"reason":1}).sort("$natural",1):
            history[item["customer"]]={k:item.get(k) for k in ("transcript","reason")}
    return dict(jobs=jobs,history=history,slots=slots,day=web.service_date,
                services=st.services,areas=st.areas,phases=st.phases,voice=voice.enabled(),
                public_demo=bool(PUBLIC_ORIGIN),menu=st.MENU)


class Portal(Access, web.Handler):
    def peer(self):
        return self.client_address[0]

    def reject_rate(self):
        return self.send(429,{"error":"Too many requests. Please wait before trying again."})

    def do_GET(self):
        if self.headers.get("Host")!=web.HOST:
            return self.send(403,{})
        if PUBLIC_ORIGIN and self.path.startswith("/admin"):
            return self.send(404,{})
        if self.path in ("/admin/api","/admin/verified") and not self.authorized():
            return self.send(401,{"locked":True})
        if self.path in ("/api","/admin/api"):
            if not security.limits.allow(("get",self.peer()),150,60):
                return self.reject_rate()
            try:
                return self.send(200,st.state() if self.path=="/admin/api" else personal(self.owner()))
            except Exception as e:
                web.event("state_error",error=type(e).__name__)
                return self.send(503,{"error":"Database unavailable"})
        if self.path=="/admin/verified":
            self.path="/verified"
            return super().do_GET()
        if self.path not in ("/","/admin","/studio.js","/studio.css","/services.png","/repair.png","/manrope.woff2","/dm-sans.woff2"):
            return self.send(404,{})
        super().do_GET()

    def do_POST(self):
        if (self.headers.get("Host")!=web.HOST or self.headers.get("Origin")!=(PUBLIC_ORIGIN or "http://"+web.HOST)
            or self.headers.get("Content-Type","").split(";",1)[0].strip().lower()!="application/json"):
            return self.send(403,{})
        if PUBLIC_ORIGIN and self.path.startswith("/admin"):
            return self.send(404,{})
        if self.path in ("/admin/api","/admin/test") and not self.authorized():
            return self.send(401,{"error":"Please sign in again."})
        if self.path=="/admin/test":
            self.path="/test"
            return super().do_POST()
        if self.path not in ("/api","/admin/api","/admin/login","/admin/logout"):
            return self.send(404,{})
        if not security.limits.allow(("post",self.peer()),60,60):
            return self.reject_rate()
        try:
            payload=security.load_request(self)
        except (ValueError,UnicodeError,TypeError,RecursionError):
            return self.send(400,{"error":"Invalid request."})
        if self.path=="/admin/login":
            if set(payload)!={"email","password"}:
                return self.send(400,{"error":"Invalid login."})
            return self.signin(payload)
        if self.path=="/admin/logout":
            return self.signout()
        acquired=False
        try:
            if self.path=="/api":
                security.public_payload(payload)
                owner=self.owner()
                if not security.limits.allow(("owner",owner),20,60):
                    return self.reject_rate()
                if payload["op"]=="create" and not security.limits.allow(("book-ip",self.peer()),12,600):
                    return self.reject_rate()
                acquired=security.public_work.acquire(blocking=False)
                if not acquired:
                    return self.send(429,{"error":"Service busy. Please retry shortly."})
            with st.lock:
                if self.path=="/admin/api":
                    cid=st.action(payload)
                elif payload["op"]=="create":
                    cid=st.create(payload,owner)
                elif payload["customer"] in owned(owner):
                    cid=st.action(dict(op="reply",customer=payload["customer"],text=payload["text"]))
                else:
                    return self.send(403,{"error":"Access denied."})
            self.send(200,{"customer":cid})
        except PermissionError:
            self.send(403,{"error":"Access denied."})
        except ValueError as exc:
            self.send(409,{"error":str(exc) if exc.args and isinstance(exc.args[0],str) and len(exc.args[0])<=180 else "Invalid request."})
        except (KeyError,TypeError):
            self.send(400,{"error":"Invalid request."})
        except Exception as exc:
            web.event("portal_error",error=type(exc).__name__)
            self.send(503,{"error":"Check the latest schedule before retrying."})
        finally:
            if acquired:
                security.public_work.release()


if __name__ == "__main__":
    testing = os.environ.get("STUDIO_BROWSER_TEST") == "1"
    demo = os.environ.get("STUDIO_VOICE_DEMO")=="1" and not testing
    port = 8792 if testing else (8793 if demo else 8790)
    web.HOST = f"127.0.0.1:{port}"
    if PUBLIC_ORIGIN:
        if testing or demo:
            raise SystemExit("Public preview cannot use live calling or the browser test fixture.")
        web.HOST = PUBLIC_ORIGIN.split("://",1)[1]
        os.environ["CALLS_ENABLED"]="false"
        if os.getenv("STUDIO_PUBLIC_MODEL")!="1":
            os.environ["GOOGLE_API_KEY"]=""
        os.environ["LANGSMITH_TRACING"]="false"
    store.schema = ("studio_public_" if PUBLIC_ORIGIN else "studio_") + web.service_date.strftime("%Y%m%d")
    if demo:
        store.schema += "01"
    store.logs = store.mongo[store.schema].conversations
    if testing:
        os.environ["CALLS_ENABLED"] = "false"
        os.environ["GOOGLE_API_KEY"] = ""
        store.schema = "studio_browser_test"
        store.logs = store.mongo[store.schema].conversations
        if os.getenv("STUDIO_RESUME") != "1":
            web.reset()
    st.setup()
    web.files.update(
        {
            "/admin": ("studio.html","text/html"),
            "/services.png": ("services.png","image/png"),
            "/repair.png": ("repair.png","image/png"),
            "/manrope.woff2": ("manrope.woff2","font/woff2"),
            "/dm-sans.woff2": ("dm-sans.woff2","font/woff2"),
            "/": ("studio.html", "text/html"),
            "/studio.js": ("studio.js", "text/javascript"),
            "/studio.css": ("studio.css", "text/css"),
        }
    )
    if voice.enabled():
        threading.Thread(target=voice.listen, daemon=True).start()
    threading.Thread(target=queue, daemon=True).start()
    print("http://" + web.HOST, flush=True)
    web.ThreadingHTTPServer(("127.0.0.1", port), Portal).serve_forever()
