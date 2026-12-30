"""Single-user local demo. The three views share one schedule and one agent."""

import os, threading
from uuid import uuid4
from psycopg.types.json import Jsonb
from . import web, store
from .graph import graph, MENU
from .intent import interrupt
from . import voice, security

lock = threading.RLock()
phases = ["Assigned", "Accepted", "En route", "Arrived", "Repairing", "Completed"]
services = ["washer", "AC", "fridge", "microwave", "purifier", "TV"]
hours = [9, 11, 13, 15, 17]
areas = [
    "Andaman and Nicobar Islands", "Andhra Pradesh", "Arunachal Pradesh", "Assam",
    "Bihar", "Chandigarh", "Chhattisgarh", "Dadra and Nagar Haveli and Daman and Diu",
    "Delhi", "Goa", "Gujarat", "Haryana", "Himachal Pradesh", "Jammu and Kashmir",
    "Jharkhand", "Karnataka", "Kerala", "Ladakh", "Lakshadweep", "Madhya Pradesh",
    "Maharashtra", "Manipur", "Meghalaya", "Mizoram", "Nagaland", "Odisha",
    "Puducherry", "Punjab", "Rajasthan", "Sikkim", "Tamil Nadu", "Telangana",
    "Tripura", "Uttar Pradesh", "Uttarakhand", "West Bengal",
]
legacy_areas = ["Central", "North", "South"]
query = """SELECT v.*,c.name,c.area,c.appliance,c.opted_out,t.name technician,
 w.address,w.phase,w.note,w.channel,w.due,w.attempts,w.hold,
 EXISTS(SELECT FROM tickets WHERE customer=v.customer AND resolution IS NULL) blocked
 FROM visits v JOIN customers c ON c.id=v.customer JOIN technicians t ON t.id=v.tech
 JOIN work_orders w USING(customer)"""


def setup():
    with store.transaction() as db:
        if not db.execute("SELECT to_regclass('visits') v").fetchone()["v"]:
            web.reset()
        db.execute((store.ROOT / "backend/studio.sql").read_text(encoding="utf8"))
        # Preserve coverage of seeded visits in the shared mock technician pool.
        db.execute("UPDATE technicians SET areas=%s", (legacy_areas + areas,))
        if store.schema.startswith("studio_") and store.schema[7:].isdigit():
            db.execute("CREATE SCHEMA IF NOT EXISTS studio_contact")
            db.execute(
                "CREATE TABLE IF NOT EXISTS studio_contact.suppressed(phone text primary key)"
            )
            db.execute("CREATE TABLE IF NOT EXISTS studio_contact.call_attempts(phone_hash text NOT NULL, attempted timestamptz NOT NULL DEFAULT now())")
            db.execute("CREATE INDEX IF NOT EXISTS call_attempts_time ON studio_contact.call_attempts(attempted)")
            db.execute(
                "INSERT INTO studio_contact.suppressed SELECT phone FROM suppressed ON CONFLICT DO NOTHING"
            )
            db.execute(
                "INSERT INTO suppressed SELECT phone FROM studio_contact.suppressed ON CONFLICT DO NOTHING"
            )


def log(db, cid, msg):
    db.execute("INSERT INTO timeline(customer,message) VALUES(%s,%s)", (cid, msg))


def state():
    data = web.snapshot()
    with store.transaction() as db:
        data.update(
            jobs=db.execute(query + " ORDER BY hour,tech").fetchall(),
            team=db.execute("SELECT * FROM technicians ORDER BY id").fetchall(),
            cases=db.execute("SELECT * FROM tickets ORDER BY id DESC").fetchall(),
            events=db.execute(
                "SELECT * FROM timeline ORDER BY id DESC LIMIT 60"
            ).fetchall(),
            services=services,
            areas=areas,
            phases=phases,
            voice=voice.enabled(),
            faq=web.json.loads(
                (store.ROOT / "data/faq.json").read_text(encoding="utf-8-sig")
            ),
        )
    return data


def field(p, key):
    return security.text_field(p.get(key),key,{"name":80,"address":140,"problem":140,"landmark":100}.get(key,150))


def create(p, owner=None):
    name, address, area, appliance, problem, landmark = [
        field(p, k)
        for k in ("name", "address", "area", "appliance", "problem", "landmark")
    ]
    hour = security.booking_hour(p["hour"])
    if p.get("phone") and p.get("consent") is not True:
        raise ValueError("Please confirm permission for this automated call.")
    phone = voice.normalize(p.get("phone")) if p.get("consent") is True else ""
    if phone and not voice.enabled():
        raise ValueError("Phone calls are disabled on this portal.")
    if phone and not voice.allowed(phone):
        if voice.verified_mode():
            raise ValueError("Verify this number in Twilio first, or clear the phone and consent to simulate.")
        raise ValueError("This recipient is not on the approved list.")
    if (
        hour not in hours
        or appliance not in services
        or area not in areas + legacy_areas
    ):
        raise ValueError("Unsupported location, service or time")
    urgent = interrupt(problem)[0]
    with store.transaction() as db:
        db.execute("LOCK TABLE visits IN SHARE ROW EXCLUSIVE MODE")
        if owner:
            request_id=p.get("request_id")
            if request_id:
                prior=db.execute("SELECT customer FROM work_orders WHERE owner_key=%s AND request_key=%s",(owner,request_id)).fetchone()
                if prior:
                    return prior["customer"]
            duplicate=db.execute("""SELECT w.customer FROM work_orders w JOIN visits v USING(customer)
                JOIN customers c ON c.id=w.customer
                WHERE w.owner_key=%s AND v.status IN ('pending','confirmed') AND c.name=%s AND w.address=%s
                AND c.appliance=%s AND v.hour=%s AND v.day=service_day() AND c.area=%s""",
                (owner,name,address,appliance,hour,area)).fetchone()
            if duplicate:
                return duplicate["customer"]
            if db.execute("SELECT count(*) AS n FROM work_orders WHERE owner_key=%s AND created_at>now()-interval '10 minutes'",(owner,)).fetchone()["n"]>=3:
                raise ValueError("Too many new bookings. Please wait before creating another.")
        if (
            phone
            and db.execute("SELECT FROM suppressed WHERE phone=%s", (phone,)).fetchone()
            is not None
        ):
            raise ValueError("This number has opted out.")
        tech = db.execute(
            """SELECT id FROM technicians t WHERE available AND %s=ANY(skills) AND %s=ANY(areas)
            AND NOT EXISTS(SELECT FROM final_schedule WHERE tech=t.id AND hour=%s)
            ORDER BY (SELECT count(*) FROM final_schedule WHERE tech=t.id),id LIMIT 1""",
            (appliance, area, hour),
        ).fetchone()
        if not tech:
            raise ValueError("That block is full. Please select another time.")
        cid = db.execute("SELECT max(id)+1 id FROM customers").fetchone()["id"]
        db.execute(
            "INSERT INTO customers(id,name,appliance,area) VALUES(%s,%s,%s,%s)",
            (cid, name, appliance, area),
        )
        details = dict(problem=problem, landmark=landmark, slot=hour)
        db.execute(
            "INSERT INTO visits VALUES(%s,%s,service_day(),%s,'pending',%s)",
            (cid, tech["id"], hour, Jsonb(details)),
        )
        db.execute(
            """INSERT INTO work_orders(customer,address,phone,channel,owner_key,request_key,due) VALUES(%s,%s,%s,%s,%s,%s,
          CASE WHEN %s THEN null ELSE now()+make_interval(secs=>%s) END)""",
            (
                cid,
                address,
                phone or None,
                "Phone queued" if phone else "Simulation queued",
                owner,
                p.get('request_id') if owner else None,
                urgent,
                max(1, int(os.getenv("CALL_DELAY_SECONDS", "30"))),
            ),
        )
        log(db, cid, "Booking received · awaiting confirmation")
    if urgent:
        turn(cid, problem)
    return cid


def ticket(db, cid, msg):
    db.execute(
        "INSERT INTO tickets(customer,priority,reason) VALUES(%s,'handoff',%s)",
        (cid, msg),
    )
    db.execute("UPDATE work_orders SET due=null,hold=true WHERE customer=%s", (cid,))
    log(db, cid, msg)


def turn(cid, text, telephone=False):
    if not isinstance(text, str) or len(text) > 500:
        raise ValueError("Reply too long")
    with store.transaction() as db:
        j = db.execute(query + " WHERE v.customer=%s", (cid,)).fetchone()
        if not j or j["status"] == "cancelled" or j["phase"] == "Completed":
            raise ValueError("Visit closed")
        emergency, stop, _ = interrupt(text)
        if (j["blocked"] or j["phase"] != "Assigned" or j["opted_out"]) and not (
            emergency or stop
        ):
            raise ValueError("This visit needs help from dispatch.")
    last = store.logs.find_one({"customer": cid}, {"_id": 0}, sort=[("$natural", -1)])
    s = last or dict(customer=cid, transcript=[{"agent": MENU}])
    if not last or last["status"] in web.closed:
        s = dict(
            customer=cid,
            transcript=s["transcript"],
            details=j["details"],
            action="",
            human=False,
        )
    if last and last["status"] == "clarify" and "after lunch" in last["text"].lower():
        s["action"] = "move"
    if telephone:
        from .spoken import language,greet
        s["spoken"]=language(text,(last or {}).get("spoken","en"))
        s["original"]=j["details"]
        s["service_address"]=j["address"]
        s["service_area"]=j["area"]
        if not last or last["status"] in web.closed:
            s["transcript"]=[*s["transcript"],{"agent":greet(j)}] if last else [{"agent":greet(j)}]
    else:
        s["spoken"]=""
        s["new_address"]=""
        s["await_address"]=False
    result = graph.invoke(
        {**s, "text": text.strip(), "request_id": str(uuid4())},
        config={"run_name": "Service confirmation"},
    )
    status = result["status"]
    with store.transaction() as db:
        db.execute(
            "UPDATE work_orders SET due=null,channel=%s WHERE customer=%s",
            (status, cid),
        )
        if telephone:
            from .spoken import say
            updated=db.execute(query+" WHERE v.customer=%s",(cid,)).fetchone()
            result["reason"]=say(result,updated)
            result["transcript"][-1]["agent"]=result["reason"]
            store.logs.update_one({"request_id":result["request_id"]},{"$set":{"reason":result["reason"],"transcript":result["transcript"]}})
        if status == "retry" and last and last["status"] == "retry":
            ticket(db, cid, "Repeated provider failure. Review before continuing.")
        if status == "unanswered":
            if j["attempts"] + 1 >= int(os.getenv("CALL_MAX_ATTEMPTS", "3")):
                ticket(db, cid, "No answer after configured attempt limit")
            else:
                db.execute(
                    "UPDATE work_orders SET due=now()+interval '15 minutes' WHERE customer=%s",
                    (cid,),
                )
            db.execute(
                "UPDATE work_orders SET attempts=attempts+1 WHERE customer=%s", (cid,)
            )
        if status == "stop" or stop:
            if store.schema.startswith("studio_") and store.schema[7:].isdigit():
                db.execute(
                    "INSERT INTO studio_contact.suppressed SELECT phone FROM work_orders WHERE customer=%s AND phone IS NOT NULL ON CONFLICT DO NOTHING",
                    (cid,),
                )
            db.execute(
                "INSERT INTO suppressed SELECT phone FROM work_orders WHERE customer=%s AND phone IS NOT NULL ON CONFLICT DO NOTHING",
                (cid,),
            )
            db.execute(
                "UPDATE work_orders SET due=null,hold=true WHERE customer=%s OR phone IN (SELECT phone FROM suppressed)",
                (cid,),
            )
        if status == "confirmed":
            db.execute("UPDATE work_orders SET hold=false WHERE customer=%s", (cid,))
        log(db, cid, result["reason"])
    return result


def action(p):
    op = p["op"]
    if op == "create":
        return create(p)
    cid = int(p.get("customer", 0))
    if op == "reply":
        turn(cid, p["text"], telephone=p.get("spoken") is True)
    elif op == "campaign":
        with store.transaction() as db:
            rows = db.execute(
                query
                + " WHERE v.status='pending' AND w.phone IS NULL AND NOT c.opted_out AND NOT w.hold AND w.due IS NULL"
            ).fetchall()
        for j in rows:
            if j["blocked"] or j["customer"] > 10:
                continue
            n = j["customer"]
            if store.logs.find_one({"customer": n}):
                continue
            turn(n, {2: "2", 3: "", 4: "Burning smell", 5: "support"}.get(n, "1"))
            if n not in (2, 3, 4, 5):
                turn(
                    n,
                    f"Washer leaking near Gate {n} at {j['hour'] if j['hour'] <= 11 else j['hour'] - 12} {'am' if j['hour'] <= 11 else 'pm'}",
                )
    elif op == "leave":
        tech = int(p["tech"])
        with store.transaction() as db:
            db.execute("LOCK TABLE visits IN SHARE ROW EXCLUSIVE MODE")
            available = db.execute(
                "UPDATE technicians SET available=NOT available WHERE id=%s RETURNING available",
                (tech,),
            ).fetchone()["available"]
            for j in db.execute(
                query
                + " WHERE tech=%s AND v.status!='cancelled' AND phase!='Completed'",
                (tech,),
            ).fetchall():
                if available:
                    continue
                alt = db.execute(
                    """SELECT id FROM technicians t WHERE available AND %s=ANY(skills) AND %s=ANY(areas)
                    AND NOT EXISTS(SELECT FROM final_schedule WHERE tech=t.id AND hour=%s) ORDER BY id LIMIT 1""",
                    (j["appliance"], j["area"], j["hour"]),
                ).fetchone()
                if alt and j["phase"] == "Assigned":
                    db.execute(
                        "UPDATE visits SET tech=%s WHERE customer=%s",
                        (alt["id"], j["customer"]),
                    )
                    log(db, j["customer"], "Reassigned due to leave")
                else:
                    ticket(
                        db,
                        j["customer"],
                        "Technician unavailable. Review before dispatch.",
                    )
    elif op == "resolve":
        with store.transaction() as db:
            note = field(p, "note")
            row = db.execute(
                "UPDATE tickets SET resolution=%s WHERE id=%s AND resolution IS NULL RETURNING customer",
                (note, int(p["id"])),
            ).fetchone()
            if not row:
                raise ValueError("Already closed")
            cid = row["customer"]
            db.execute("UPDATE work_orders SET hold=false WHERE customer=%s", (cid,))
            log(db, cid, "Support · " + note)
    elif op in ("next", "issue"):
        with store.transaction() as db:
            j = db.execute(
                query + " WHERE v.customer=%s AND t.available FOR UPDATE OF v,w", (cid,)
            ).fetchone()
            if (
                not j
                or j["tech"] != int(p["tech"])
                or j["status"] != "confirmed"
                or j["blocked"]
                or j["hold"]
                or j["phase"] != p["phase"]
                or j["phase"] == "Completed"
            ):
                raise ValueError("Dispatch blocked or assignment changed.")
            if op == "issue":
                ticket(db, cid, field(p, "note"))
            else:
                phase = phases[phases.index(j["phase"]) + 1]
                db.execute(
                    "UPDATE work_orders SET phase=%s,note=%s WHERE customer=%s",
                    (phase, p.get("note", "")[:200], cid),
                )
                if phase == "Completed":
                    db.execute(
                        "UPDATE visits SET status='completed' WHERE customer=%s",
                        (cid,),
                    )
                log(db, cid, phase)
    else:
        raise ValueError("Unknown operation")
    return cid
