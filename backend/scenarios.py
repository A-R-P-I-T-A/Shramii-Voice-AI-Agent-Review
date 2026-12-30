"""Execute one compulsory case in a dedicated child process with its own DB namespace."""
from datetime import datetime,timezone


def run_case(number):
    import os,time
    begin=time.monotonic()
    os.environ["LANGSMITH_TRACING"]="false"
    from tests.check import cases
    from backend import store
    from backend.graph import MENU,graph
    store.schema="review_lab_cases"
    store.logs=store.mongo[store.schema].conversations
    store.reset()
    cid,replies,expected=cases[number-1]
    state={"customer":cid,"human":False,"transcript":[{"agent":MENU}]}
    turns=[]
    with store.transaction() as db:
        before=db.execute("SELECT status,hour,opted_out FROM visits JOIN customers ON customers.id=customer WHERE customer=%s",(cid,)).fetchone()
    for reply in replies:
        state=graph.invoke({**state,"text":reply})
        turns.append({k:state.get(k) for k in ("text","status","reason","decision_reason","route","details","evidence","metrics","response_id","mongo_id")})
    with store.transaction() as db:
        responses=db.execute("SELECT id,reply FROM call_responses WHERE customer=%s ORDER BY id",(cid,)).fetchall()
        visit=db.execute("""SELECT status,hour,opted_out FROM visits JOIN customers ON customers.id=customer
            WHERE customer=%s""",(cid,)).fetchone()
        tickets=db.execute("SELECT priority FROM tickets WHERE customer=%s",(cid,)).fetchall()
    saved=list(store.logs.find({"customer":cid},{"status":1,"decision_reason":1,"details":1}))
    for doc in saved:
        doc["_id"]=str(doc["_id"])
    passed=(expected==state["status"] and [r["reply"] or "" for r in responses]==replies
        and [d["status"] for d in saved]==[t["status"] for t in turns]
        and [d["_id"] for d in saved]==[t["mongo_id"] for t in turns]
        and bool(tickets)==(number in (3,6,7)) and visit["status"]=="pending"
        and visit["opted_out"]==(number==8) and (number!=7 or bool(state["evidence"])))
    return dict(case=number,passed=passed,expected=expected,actual=state["status"],turns=turns,visit=visit,
                latency_ms=round(1000*(time.monotonic()-begin),1),inputs=replies,
                model_calls=sum(t["metrics"]["model_calls"] for t in turns),
                postgres={"before":before,"after":visit,"inserted_responses":responses,"tickets":tickets},
                mongo=saved,documents=len(saved),responses=len(responses),tickets=tickets,at=datetime.now(timezone.utc).isoformat())
