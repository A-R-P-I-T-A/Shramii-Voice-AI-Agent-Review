"""Exercise real PostgreSQL allocation, rollback, constraints and contention."""
import json,os
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from psycopg.errors import UniqueViolation,CheckViolation
from backend import store
store.schema="acceptance_alloc"
store.logs=store.mongo[store.schema].conversations
report={}
details={"problem":"Drum jammed","landmark":"River Gate","slot":17}


def run():
    store.reset()
    with store.transaction() as db:
        db.execute("UPDATE customers SET area='North' WHERE id=11")
        db.execute("UPDATE standby_script SET reply='2' WHERE customer=12")
        db.execute("UPDATE waitlist SET requested=requested-interval '1 hour' WHERE customer=14")
        db.execute("UPDATE waitlist SET requested=requested-interval '2 hours' WHERE customer IN (11,12)")
        report["original"]=db.execute("SELECT * FROM visits WHERE customer=1").fetchone()
    status,reply=store.book(1,"move",details)
    assert status=="confirmed" and "standby" not in reply.lower()
    with store.transaction() as db:
        report["events"]=db.execute("SELECT * FROM standby_events ORDER BY id").fetchall()
        assert [(row["customer"],row["event"]) for row in report["events"]]==[(12,"offer"),(12,"declined"),(14,"offer"),(14,"accepted")]
        assert db.execute("SELECT status FROM waitlist WHERE customer=11").fetchone()["status"]=="waiting"
        assert db.execute("SELECT customer FROM final_schedule WHERE tech=1 AND hour=9").fetchone()["customer"]==14
        report["new"]=db.execute("SELECT * FROM visits WHERE customer=1").fetchone()
        assert report["new"]["hour"]==17 and report["new"]["tech"]==2
        report["schedule"]=db.execute(Path("acceptance/schedule.sql").read_text()).fetchall()
        assert len(report["schedule"])==11
        assert not db.execute("""SELECT 1 FROM final_schedule a JOIN final_schedule b
            ON a.customer<b.customer AND a.tech=b.tech AND a.day=b.day AND abs(a.hour-b.hour)<2""").fetchall()
    for hour,error in [(9,UniqueViolation),(10,CheckViolation)]:
        try:
            with store.transaction() as db:
                db.execute("INSERT INTO visits VALUES(13,1,service_day(),%s,'pending','{}')",(hour,))
        except error as exc:
            report[str(hour)]=dict(sqlstate=exc.sqlstate,constraint=exc.diag.constraint_name)
        else:
            raise AssertionError("Conflict accepted")
    store.reset()
    with store.transaction() as db:
        db.execute("UPDATE technicians SET available=false WHERE id<>1")
    gate=Barrier(2)
    def move(cid):
        gate.wait()
        return store.book(cid,"move",details)
    with ThreadPoolExecutor(2) as pool:
        report["race"]=list(pool.map(move,[1,4]))
    assert sorted(r[0] for r in report["race"])==["confirmed","full"]
    with store.transaction() as db:
        assert db.execute("SELECT count(*) n FROM final_schedule WHERE hour=17").fetchone()["n"]==1
        assert db.execute("SELECT count(*) n FROM visits WHERE customer IN(1,4) AND status='pending'").fetchone()["n"]==1
    store.reset()
    with store.transaction() as db:
        db.execute("ALTER TABLE standby_events ADD CONSTRAINT injected_failure CHECK(event!='accepted')")
    try:
        store.book(1,"move",details)
    except CheckViolation:
        with store.transaction() as db:
            assert db.execute("SELECT * FROM visits WHERE customer=1").fetchone()==report["original"]
            assert not db.execute("SELECT * FROM standby_events").fetchall()
            assert db.execute("SELECT count(*) n FROM waitlist WHERE status='waiting'").fetchone()["n"]==4
            report["controlled_failure"]="Rollback restored the original visit and queue. No partial offer committed."
    else:
        raise AssertionError("Expected injected failure")
    Path("acceptance/allocation.json").write_text(json.dumps(report,default=str,indent=2),encoding="utf8")
    print("PASS: release, eligibility, decline, FIFO acceptance, both constraints, race and atomic rollback")


if __name__=="__main__":
    run()
