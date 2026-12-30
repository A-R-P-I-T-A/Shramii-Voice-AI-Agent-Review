import os
os.environ["SHRAMII_TEST"]="1"
from backend.main import simulate,store,schedule
from psycopg.errors import UniqueViolation
from pathlib import Path
import json

cases = [
    (1,["7"],"invalid"),
    (2,[""],"unanswered"),
    (3,["1","Actually, I will not be home"],"handoff"),
    (4,["Come sometime after lunch, maybe"],"clarify"),
    (10,["3","09:00"],"full"),
    (6,["1","Burning smell from appliance"],"urgent"),
    (7,["How much will the repair cost?"],"handoff"),
    (8,["Do not call me again"],"stop"),
]


def run():
    store.reset()
    report = []
    for cid, replies, expected in cases:
        state = simulate(cid,replies)
        assert state["status"]==expected,state
        assert state["human"]==(expected in ("handoff","urgent"))
        with store.transaction() as db:
            saved = db.execute("SELECT reply FROM call_responses WHERE customer=%s ORDER BY id",(cid,)).fetchall()
            assert [x["reply"] or "" for x in saved]==replies
            assert store.logs.count_documents({"customer":cid})==len(replies)
            if expected=="stop":
                assert db.execute("SELECT opted_out FROM customers WHERE id=8").fetchone()["opted_out"]
            if cid==7:
                assert state["evidence"] and "unavailable" in state["reason"]
        report.append(dict(inputs=replies,status=expected,reason=state["reason"]))
    assert simulate(8,[])["status"]=="skipped"
    retry=simulate(10,["3","09:00","17"])
    assert retry["status"]=="missing" and retry["details"]=={"slot":17}
    with store.transaction() as db:
        assert db.execute("SELECT count(*) AS n FROM final_schedule WHERE status='pending'").fetchone()["n"]==10
        assert db.execute("SELECT count(*) AS n FROM tickets").fetchone()["n"]==3
    assert simulate(9,["2"])["status"]=="cancelled"
    with store.transaction() as db:
        assert db.execute("SELECT tech,hour FROM final_schedule WHERE customer=11").fetchone()==dict(tech=3,hour=13)
        assert db.execute("SELECT count(*) AS n FROM final_schedule").fetchone()["n"]==10
    try:
        with store.transaction() as db:
            db.execute("INSERT INTO visits VALUES(12,1,service_day(),9,'pending','{}')")
    except UniqueViolation:
        print("Duplicate rejected")
    else:
        raise AssertionError("Conflict accepted")
    schedule()
    for name,obj in [("results",report),("mongo-example",store.logs.find_one({"human":True}))]:
        Path("acceptance",name+".json").write_text(json.dumps(obj,indent=2,default=str,ensure_ascii=False),encoding="utf8")
    print("8 cases passed plus standby and duplicate checks")


if __name__=="__main__":
    run()
