"""Role checks and deterministic time events for the isolated operations desk."""


class Policy:
    def manage(self,r):
        self.actor=r.get("actor","")
        person=self.one("SELECT role FROM staff WHERE name=%s",self.actor)
        if not person:
            return "Denied"
        role=person["role"]
        action=r["action"]
        target=r.get("target")
        if role=="support" and action in ("claim","resolve"):
            if action=="claim":
                sql="""UPDATE tickets SET owner=%s WHERE id=%s AND owner IS NULL AND priority='support'
                    AND resolution IS NULL RETURNING customer"""
                params=(self.actor,target)
            else:
                if not r.get("reason","").strip():
                    return "Resolution required"
                sql="""UPDATE tickets SET resolution=%s WHERE id=%s AND owner=%s AND resolution IS NULL RETURNING customer"""
                params=(r["reason"],target,self.actor)
            row=self.one(sql,*params)
            if row:
                self.cid=row["customer"]
                return "Claimed" if action=="claim" else "Resolved: "+r["reason"]
            return "Unavailable"
        if role=="emergency" and action=="ack":
            row=self.one("""UPDATE alerts SET acknowledged=true WHERE ticket=%s
                AND responder=%s AND NOT acknowledged RETURNING ticket""",target,self.actor)
            return "Acknowledged" if row else "Unavailable"
        if action=="leave" and role in ("tech","admin"):
            tech=self.one("SELECT * FROM technicians WHERE id=%s",target)
            if tech and (role=="admin" or tech["name"]==self.actor):
                return self.leave(tech)
        if role!="admin":
            return "Denied"
        if action=="advance" and type(target)==int and 0<target<=2880-self.now:
            return self.advance(target)
        if action=="fail":
            self.cid=target
            row=self.one("UPDATE customers SET delivery_failure=NOT delivery_failure WHERE id=%s RETURNING delivery_failure",target)
            return "Failure simulation "+str(row["delivery_failure"]) if row else "Unknown customer"
        if action=="support":
            self.cid=target
            return self.ticket(r.get("reason") or "Requested assistance")
        if action in ("approve","retain") and r.get("reason","").strip():
            self.cid=target
            v=self.one("SELECT * FROM visits WHERE customer=%s AND status='unresolved'",target)
            if not v:
                return "No unresolved visit"
            if action=="approve":
                self.release(v)
                self.notify(target,"admin cancellation")
            return action+" / "+r["reason"]
        return "Action unavailable"

    def notify(self,cid,kind):
        customer=self.one("SELECT * FROM customers WHERE id=%s",cid)
        if customer["opted_out"]:
            return
        done=self.one("""INSERT INTO notifications(customer,kind,minute,attempts,status)
            VALUES(%s,%s,%s,0,'pending') ON CONFLICT DO NOTHING RETURNING id""",
            cid,kind,self.now)
        if not done:
            return
        for attempt in range(1,4):
            failed=self.one("SELECT delivery_failure FROM customers WHERE id=%s",cid)["delivery_failure"]
            status="failed" if failed else "delivered"
            self.db.execute("INSERT INTO delivery_attempts VALUES(%s,%s,%s,%s)",
                            (done["id"],attempt,status,self.now))
            self.db.execute("UPDATE notifications SET attempts=%s,status=%s WHERE id=%s",
                            (attempt,status,done["id"]))
            if not failed:
                return
        original=self.cid
        self.cid=cid
        self.ticket("Delivery failed after three attempts: "+kind)
        self.cid=original

    def advance(self,delta):
        target=self.now+delta
        while True:
            event=self.one("""SELECT min(due) due FROM (
                SELECT expires due FROM offers WHERE status='open'
                UNION ALL SELECT deadline FROM alerts WHERE NOT acknowledged AND responder='Asha'
                UNION ALL SELECT hour*60+offset_min FROM visits CROSS JOIN
                (VALUES(0),(720),(1080)) AS offsets(offset_min) WHERE status='pending'
                ) q WHERE due>%s AND due<=%s""",self.now,target)["due"]
            if event is None:
                break
            self.now=event
            self.db.execute("""UPDATE alerts SET responder='Joy' WHERE deadline<=%s
                AND responder='Asha' AND NOT acknowledged""",(event,))
            for v in self.db.execute("""SELECT v.* FROM visits v JOIN offers o USING(customer)
                WHERE o.status='open' AND expires<=%s AND v.status='held' ORDER BY o.id""",(event,)).fetchall():
                self.answer_offer(v,0)
            for v in self.db.execute("SELECT * FROM visits WHERE status='pending' ORDER BY customer").fetchall():
                offset=event-v["hour"]*60
                cid=v["customer"]
                if offset in (0,720):
                    self.notify(cid,"confirmation request" if offset==0 else "final reminder: cancellation in 6h")
                if offset==1080:
                    ok=self.one("""SELECT count(*) n FROM notifications WHERE customer=%s AND status='delivered'
                        AND kind IN ('confirmation request','final reminder: cancellation in 6h')""",cid)["n"]
                    if ok==2 and not self.one("""SELECT 1 FROM tickets WHERE customer=%s AND owner IS NOT NULL
                        AND resolution IS NULL""",cid):
                        self.release(v)
                        self.notify(cid,"automatic cancellation")
        self.now=target
        self.db.execute("UPDATE clock SET minute=%s",(target,))
        self.cid=None
        return f"Clock minute {target}"

    def leave(self,tech):
        self.db.execute("UPDATE technicians SET available=false WHERE id=%s",(tech["id"],))
        visits=self.db.execute("SELECT * FROM final_schedule WHERE tech=%s ORDER BY hour",(tech["id"],)).fetchall()
        actions=[]
        for v in visits:
            self.cid=v["customer"]
            replacement=self.available(v["hour"])
            if replacement:
                self.db.execute("UPDATE visits SET tech=%s WHERE customer=%s",(replacement["id"],self.cid))
                self.db.execute("UPDATE offers SET tech=%s WHERE customer=%s AND status='open'",(replacement["id"],self.cid))
                self.notify(self.cid,"technician changed to "+str(replacement["id"]))
                actions.append(f"{self.cid} reassigned to {replacement['id']}")
            else:
                self.db.execute("UPDATE visits SET status='unresolved' WHERE customer=%s",(self.cid,))
                if v["status"]=="held":
                    self.db.execute("UPDATE offers SET status='withdrawn' WHERE customer=%s AND status='open'",(self.cid,))
                    self.db.execute("UPDATE waitlist SET status='waiting' WHERE customer=%s",(self.cid,))
                self.ticket("Technician unavailable. Administrator decision required.")
                actions.append(f"{self.cid} unresolved")
        self.cid=None
        return tech["name"]+" unavailable. "+", ".join(actions)
