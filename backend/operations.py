"""A separate, local simulation. Mock caller ID comes from the channel adapter."""
import re
from contextlib import contextmanager
from . import store
from .graph import SAFETY


class Desk:
    def __init__(self,test=False):
        self.schema="repair_lab_test" if test else "repair_lab"
        self.logs=store.mongo[self.schema].events

    @contextmanager
    def session(self,reset=False):
        with store.transaction() as db:
            db.execute("SELECT pg_advisory_xact_lock(hashtext(%s))",(self.schema,))
            if reset:
                db.execute(f"DROP SCHEMA IF EXISTS {self.schema} CASCADE")
                db.execute(f"CREATE SCHEMA {self.schema}")
            db.execute(f"SET search_path TO {self.schema}")
            if reset:
                for file in ("submission/schema.sql","backend/operations.sql"):
                    db.execute((store.ROOT/file).read_text(encoding="utf-8-sig"))
                self.logs.delete_many({})
            yield db

    def reset(self):
        with self.session(True):
            pass

    def run(self,request):
        with self.session() as db:
            op=Operation(db)
            result=op.execute(request)
            event=db.execute("INSERT INTO events(minute,actor,customer,action,reason) VALUES(%s,%s,%s,%s,%s) RETURNING id",
                    (op.now,op.actor,op.cid,request["action"],result)).fetchone()
        self.logs.insert_one({"event":event["id"],"request":request,"result":result,"customer":op.cid})
        return result


from .policy import Policy


class Operation(Policy):
    def __init__(self,db):
        self.db=db
        self.now=self.one("SELECT minute FROM clock")["minute"]
        self.cid=None
        self.actor="caller"

    def one(self,sql,*params):
        return self.db.execute(sql,params).fetchone()

    def ticket(self,reason,phone=None,urgent=False):
        priority="urgent" if urgent else "support"
        row=self.one("""INSERT INTO tickets(customer,priority,reason,contact,opened)
            VALUES(%s,%s,%s,%s,%s) RETURNING id""",self.cid,priority,reason,phone,self.now)
        if urgent:
            self.db.execute("INSERT INTO alerts VALUES(%s,'Asha',%s,false)",(row["id"],self.now+5))
            return SAFETY
        return "Human review: "+reason

    def execute(self,r):
        if r["action"]!="incoming":
            return self.manage(r)
        phone=re.sub(r"[^0-9]","",r.get("phone",""))
        if phone.startswith("91") and len(phone)==12:
            phone=phone[2:]
        message=r.get("message","").casefold()
        stop=re.search("do not call|don't call|stop calling|call mat|फोन मत",message)
        if stop and phone:
            self.db.execute("INSERT INTO suppression VALUES(%s) ON CONFLICT DO NOTHING",(phone,))
            self.db.execute("UPDATE customers SET opted_out=true WHERE phone=%s",(phone,))
        if re.search("burning|smoke|spark|shock|fire|धुआ|जलने|jalne",message):
            return self.ticket("Hazard: "+message[:200],phone,True)
        if stop:
            return "Opt-out recorded" if phone else "No contact supplied. No call will be placed."
        if len(phone)!=10 or not phone.startswith("000"):
            return "Use a synthetic ten-digit number starting with 000."
        name=r.get("name","").strip()
        model=r.get("product","").strip()
        if re.search(r"\b(human|agent|support)\b",message):
            return self.ticket("Caller requested human assistance",phone)
        if not name or not model:
            return "Confirm your name and purchased model. No order ID needed."
        matches=self.db.execute("""SELECT c.id FROM customers c JOIN products p ON c.id=p.customer
             WHERE c.phone=%s AND lower(c.name)=lower(%s) AND lower(p.model)=lower(%s)""",
             (phone,name,model)).fetchall()
        if r.get("reject") is True:
            return self.ticket("Caller rejected the match. Recheck identity before any disclosure.",phone)
        if len(matches)!=1:
            return self.ticket("Identity unclear. Verify using registered contact before disclosure.",phone)
        self.cid=matches[0]["id"]
        if self.one("SELECT id FROM tickets WHERE customer=%s AND owner IS NOT NULL AND resolution IS NULL",self.cid):
            return "Paused for human support"
        visit=self.one("SELECT * FROM visits WHERE customer=%s AND status<>'cancelled'",self.cid)
        intent=r.get("intent")
        if intent==5:
            return f"{visit['status']} at {visit['hour']:02}:00 IST" if visit else "No active visit"
        if not r.get("approved") is True:
            return "Explicit approval required"
        if type(intent)!=int or intent not in (1,2,3,4,5):
            return "Choose a valid action"
        if visit and visit["status"]=="held":
            return self.answer_offer(visit,intent)
        if intent==4 and not visit:
            return self.allocate(r,None)
        if not visit and intent==1 and self.one("SELECT 1 FROM notifications WHERE customer=%s AND kind='automatic cancellation'",self.cid):
            self.db.execute("""INSERT INTO waitlist(customer,preferred,requested) VALUES(%s,ARRAY[9,11,13,15,17],clock_timestamp())
                ON CONFLICT(customer) DO UPDATE SET requested=excluded.requested,status='waiting'
                WHERE waitlist.status<>'waiting'""",(self.cid,))
            return "Late response. Waitlisted"
        if not visit:
            return "No active visit"
        if visit["status"]=="unresolved":
            return "Awaiting administrator review"
        if self.now>=1440+visit["hour"]*60:
            return self.ticket("Visit time passed. Check with support.")
        if intent==1:
            self.db.execute("UPDATE visits SET status='confirmed' WHERE customer=%s",(self.cid,))
            self.notify(self.cid,"confirmed")
            return "Confirmed"
        if intent==2:
            self.release(visit)
            self.notify(self.cid,"cancelled")
            return "Cancelled"
        if intent==3:
            return self.allocate(r,visit)
        return "Choose a valid action for the current visit"

    def available(self,hour):
        if hour not in (9,11,13,15,17) or self.now>=1440+hour*60:
            return None
        return self.one("""SELECT t.id FROM technicians t JOIN customers c ON c.id=%s
            WHERE available AND c.appliance=ANY(skills) AND c.area=ANY(areas)
            AND starts<=%s AND ends>=%s AND NOT EXISTS(
                SELECT 1 FROM final_schedule WHERE tech=t.id AND hour=%s AND customer<>c.id)
            ORDER BY (SELECT count(*) FROM final_schedule WHERE tech=t.id),t.id LIMIT 1""",
            self.cid,hour,hour+2,hour)

    def allocate(self,r,old):
        hour=r.get("hour")
        if hour not in (9,11,13,15,17) or self.now>=1440+hour*60:
            return "Select a service block"
        tech=self.available(hour)
        if not tech:
            if old:
                choices=[h for h in (9,11,13,15,17) if self.available(h)]
                return "Unavailable. Original retained. Options "+str(choices)
            self.db.execute("""INSERT INTO waitlist(customer,preferred,requested,problem)
                VALUES(%s,ARRAY[%s],clock_timestamp(),%s) ON CONFLICT(customer) DO NOTHING""",
                (self.cid,hour,r.get("message","Service request")))
            return "Waitlisted"
        self.db.execute("""INSERT INTO visits(customer,tech,day,hour,status) VALUES(%s,%s,current_date+1,%s,'confirmed')
            ON CONFLICT(customer) DO UPDATE SET hour=excluded.hour,tech=excluded.tech,status='confirmed'""",
            (self.cid,tech["id"],hour))
        self.db.execute("UPDATE waitlist SET status='booked' WHERE customer=%s",(self.cid,))
        if old and (old["tech"],old["hour"])!=(tech["id"],hour):
            self.offer(old)
        self.notify(self.cid,f"booking {tech['id']} at {hour}")
        return f"Booked {hour}:00 with technician {tech['id']}"

    def release(self,v):
        self.db.execute("UPDATE visits SET status='cancelled' WHERE customer=%s",(v["customer"],))
        self.offer(v)

    def offer(self,v):
        if self.now>=1440+60*v["hour"]:
            return
        row=self.one("""SELECT w.customer FROM waitlist w JOIN customers c ON w.customer=c.id
            JOIN technicians t ON t.id=%s WHERE t.available AND c.area=ANY(t.areas)
            AND c.appliance=ANY(t.skills) AND w.duration+30<=120 AND %s=ANY(w.preferred)
            AND t.starts<=%s AND t.ends>=%s AND NOT c.opted_out AND w.status='waiting'
            AND NOT EXISTS(SELECT FROM final_schedule f WHERE f.customer=w.customer)
            ORDER BY requested,w.customer LIMIT 1 FOR UPDATE OF w""",v["tech"],v["hour"],v["hour"],v["hour"]+2)
        if not row:
            return
        cid=row["customer"]
        self.db.execute("""INSERT INTO visits(customer,tech,day,hour,status) VALUES(%s,%s,current_date+1,%s,'held')
           ON CONFLICT(customer) DO UPDATE SET hour=excluded.hour,tech=excluded.tech,status='held'""",(cid,v["tech"],v["hour"]))
        self.db.execute("UPDATE waitlist SET status='offered' WHERE customer=%s",(cid,))
        self.db.execute("INSERT INTO offers(customer,tech,hour,expires) VALUES(%s,%s,%s,%s)",
                        (cid,v["tech"],v["hour"],min(self.now+30,1440+60*v["hour"])))

        self.notify(cid,"standby offer")

    def answer_offer(self,v,intent):
        if intent not in (1,2,0):
            return "Accept or decline the hold"
        status={1:"accepted",2:"declined",0:"expired"}[intent]
        self.db.execute("UPDATE offers SET status=%s WHERE customer=%s AND status='open'",(status,v["customer"]))
        self.db.execute("UPDATE waitlist SET status=%s WHERE customer=%s",("booked" if intent==1 else status,v["customer"]))
        if intent==1:
            self.db.execute("UPDATE visits SET status='confirmed' WHERE customer=%s",(v["customer"],))
        else:
            self.release(v)
        if intent==1:
            self.notify(v["customer"],"standby confirmed")
        return status
