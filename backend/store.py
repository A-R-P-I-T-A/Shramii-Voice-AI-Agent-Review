import os
from pathlib import Path
from contextlib import contextmanager
import psycopg
from psycopg.rows import dict_row
from pymongo import MongoClient

ROOT = Path(__file__).resolve().parents[1]
from dotenv import load_dotenv
load_dotenv(ROOT / ".env")
mongo = MongoClient(os.getenv("MONGO_URI","mongodb://127.0.0.1:27037"),serverSelectionTimeoutMS=3000,socketTimeoutMS=3500,connectTimeoutMS=3000)
schema = "shramii_test" if os.getenv("SHRAMII_TEST") else "shramii_demo"
logs = mongo[schema].conversations


@contextmanager
def transaction():
    with psycopg.connect(os.getenv("PG_DSN","host=127.0.0.1 port=55432 user=repair dbname=postgres"),
                         row_factory=dict_row, connect_timeout=4) as db:
        db.execute("SET statement_timeout=3000")
        db.execute("SET lock_timeout=1800")
        db.execute("SET TIME ZONE 'Asia/Kolkata'")
        db.execute(f"SET search_path TO {schema}")
        if os.getenv("REPAIR_TODAY"):
            from datetime import date
            today=date.fromisoformat(os.environ["REPAIR_TODAY"])
            db.execute("SELECT set_config('repair.today',%s,true)",(today.isoformat(),))
        yield db


def reset():
    with transaction() as db:
        db.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
        db.execute(f"CREATE SCHEMA {schema}")
        db.execute((ROOT/"acceptance/schema.sql").read_text(encoding="utf-8-sig"))
        db.execute((ROOT/"acceptance/standby.sql").read_text(encoding="utf-8-sig"))
    logs.delete_many({})


def refill(db,old):
    """The visits lock protects the released block during synchronous mock replies."""
    rows=db.execute("""SELECT w.customer,s.reply FROM waitlist w
        JOIN customers c ON c.id=w.customer JOIN standby_script s ON s.customer=w.customer
        JOIN technicians t ON t.id=%s WHERE w.status='waiting' AND NOT c.opted_out
        AND t.available AND c.area=ANY(t.areas) AND c.appliance=ANY(t.skills)
        AND %s=ANY(w.preferred) AND NOT EXISTS (SELECT FROM final_schedule f WHERE f.customer=w.customer)
        ORDER BY w.requested,w.customer FOR UPDATE OF w""",(old["tech"],old["hour"])).fetchall()
    for row in rows:
        cid=row["customer"]
        def record(kind,message):
            db.execute("""INSERT INTO standby_events(customer,tech,day,hour,event,message)
                VALUES(%s,%s,%s,%s,%s,%s)""",(cid,old["tech"],old["day"],old["hour"],kind,message))
        record("offer",f"Tomorrow at {old['hour']:02}:00 is available. Reply 1 to accept or 2 to decline.")
        db.execute("INSERT INTO call_responses(customer,reply) VALUES(%s,%s)",(cid,row["reply"]))
        if row["reply"]!="1":
            record("declined","2")
            db.execute("UPDATE waitlist SET status='declined' WHERE customer=%s",(cid,))
            continue
        record("accepted","1")
        db.execute("UPDATE waitlist SET status='booked' WHERE customer=%s",(cid,))
        db.execute("""INSERT INTO visits VALUES (%s,%s,%s,%s,'confirmed','{}')
            ON CONFLICT(customer) DO UPDATE SET tech=excluded.tech,hour=excluded.hour,
            day=excluded.day,status='confirmed',details='{}'""",(cid,old["tech"],old["day"],old["hour"]))
        return


def book(cid, action, details, *, address=None):
    with transaction() as db:
        db.execute("LOCK TABLE visits IN SHARE ROW EXCLUSIVE MODE")
        old = db.execute("SELECT * FROM final_schedule WHERE customer=%s AND day=service_day()",(cid,)).fetchone()
        if not old:
            return "handoff","No active visit tomorrow."
        if action == "cancel":
            db.execute("UPDATE visits SET status='cancelled' WHERE customer=%s",(cid,))
            refill(db,old)
            return "cancelled","I’ve cancelled your visit for tomorrow."
        hour = details["slot"]
        choices = db.execute("""SELECT h,t.id FROM technicians t CROSS JOIN generate_series(9,17,2) h
            JOIN customers c ON c.id=%s
            WHERE t.available AND c.appliance=ANY(t.skills) AND c.area=ANY(t.areas)
            AND NOT EXISTS(SELECT FROM final_schedule v WHERE v.day=service_day() AND v.tech=t.id AND v.hour=h AND v.customer<>%s)
            ORDER BY h,(SELECT count(*) FROM final_schedule v WHERE v.tech=t.id AND v.day=service_day()),t.id""",
            (cid,cid)).fetchall()
        options = [x for x in choices if x["h"]==hour]
        if not options:
            return "full","Slot full. Choose from "+str(sorted({x["h"] for x in choices}))
        tech = old["tech"] if hour==old["hour"] and any(x["id"]==old["tech"] for x in options) else options[0]["id"]
        if address:
            db.execute("UPDATE work_orders SET address=%s WHERE customer=%s",(address,cid))
            details={**details,"landmark":"See updated address"}
        from psycopg.types.json import Jsonb
        db.execute("UPDATE visits SET tech=%s,hour=%s,status='confirmed',details=%s WHERE customer=%s",
                   (tech,hour,Jsonb(details),cid))
        name=db.execute("SELECT name FROM technicians WHERE id=%s",(tech,)).fetchone()["name"]
        reason=f"{name} will visit tomorrow at {hour:02}:00 IST. Your appointment is confirmed."
        if (hour,tech)!=(old["hour"],old["tech"]):
            refill(db,old)
        return "confirmed",reason
