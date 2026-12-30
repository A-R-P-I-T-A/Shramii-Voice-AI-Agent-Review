"""The operator console and customer form share only synthetic data."""
from .operations import Desk

desk=Desk()


def initialize():
    with desk.session() as db:
        fresh=db.execute("SELECT to_regclass('repair_lab.visits') AS t").fetchone()["t"] is None
        if not fresh:
            db.execute("""CREATE TABLE IF NOT EXISTS delivery_attempts(notification int REFERENCES notifications,
                attempt int,status text,minute int,PRIMARY KEY(notification,attempt))""")
    if fresh:
        desk.reset()


def dashboard(result=""):
    with desk.session() as db:
        data={"result":result,"minute":db.execute("SELECT minute FROM clock").fetchone()["minute"]}
        for key,sql in {
            "visits":"SELECT customer,tech,hour,status FROM visits ORDER BY tech,hour",
            "staff":"SELECT id,name,skills,areas,available FROM technicians ORDER BY id",
            "queue":"SELECT customer,preferred,status FROM waitlist ORDER BY requested,customer",
            "offers":"SELECT * FROM offers ORDER BY id DESC",
            "tickets":"SELECT id,customer,contact,priority,reason,owner,resolution FROM tickets ORDER BY id DESC",
            "alerts":"SELECT * FROM alerts ORDER BY ticket DESC",
            "delivery":"SELECT customer,kind,minute,attempts,status FROM notifications ORDER BY id DESC",
            "audit":"SELECT * FROM events ORDER BY id DESC LIMIT 25",
        }.items():
            data[key]=db.execute(sql).fetchall()
    data["history"]=list(desk.logs.find({},{"_id":0}).sort("event",-1).limit(25))
    return data


def perform(payload):
    if payload=={"action":"reset"}:
        desk.reset()
        return dashboard("Operations reset")
    if not isinstance(payload,dict) or not isinstance(payload.get("action"),str):
        raise ValueError
    if any(type(v) not in (str,int,bool) for v in payload.values()):
        raise ValueError
    return dashboard(desk.run(payload))
