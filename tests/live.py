"""Run only with a configured free model. Test schema is disposable."""
import os
import logging
import json
from pathlib import Path
logging.disable(logging.CRITICAL)
os.environ["LANGSMITH_TRACING"]="true"
os.environ.setdefault("GEMINI_MODEL","gemini-3.1-flash-lite")
os.environ['SHRAMII_TEST']='1'
from backend.main import simulate,store
from backend.graph import graph
from psycopg.errors import ForeignKeyViolation
from langchain_core.tracers.context import collect_runs
from langchain_core.tracers.langchain import wait_for_all_tracers


def run():
    if not all(os.getenv(k) for k in ("GOOGLE_API_KEY","LANGSMITH_API_KEY")) or os.getenv("LANGSMITH_TRACING","").lower()!="true":
        raise SystemExit("Private trace check requires both keys and tracing enabled.")
    store.schema="acceptance_live"
    store.logs=store.mongo[store.schema].conversations
    store.reset()
    evidence={"model":os.environ["GEMINI_MODEL"],"confirmations":[]}
    with collect_runs() as runs:
        for cid,text in [(1,"Washer leaking near Blue Gate at 9 am"),(2,"मशीन खराब है, लाल गेट के पास, सुबह 9 बजे")]:
            state=simulate(cid,["1",text])
            assert state["status"]=="confirmed" and state["details"]["slot"]==9
            with store.transaction() as db:
                assert db.execute("SELECT status FROM visits WHERE customer=%s",(cid,)).fetchone()["status"]=="confirmed"
                row=db.execute("SELECT * FROM visits WHERE customer=%s",(cid,)).fetchone()
                doc=store.logs.find_one({"customer":cid,"status":"confirmed"})
                assert doc and row["details"]==doc["details"]
                evidence["confirmations"].append({"sql":row,"mongo":doc})
        faq=simulate(3,["What is the inspection fee?"])
        assert faq["reason"]=="The inspection fee is INR 249."
        evidence["faq"]={"answer":faq["reason"],"sources":faq["evidence"]}
        Path("acceptance/live-evidence.json").write_text(json.dumps(evidence,ensure_ascii=False,default=str,indent=2),encoding="utf8")
        try:
            graph.invoke({"customer":999,"text":"1","transcript":[]},config={"run_name":"Invalid mock customer FK"})
        except ForeignKeyViolation:
            print("Graph failed as expected for unknown customer")
        else:
            raise AssertionError("Missing FK failure")
    wait_for_all_tracers()
    from langsmith import Client
    import time
    client=Client()
    verified={}
    for trace in runs.traced_runs:
        print("Collected",trace.name,trace.outputs.get("status") if trace.outputs else "error")
        if trace.parent_run_id is not None:
            continue
        if trace.name=="Visit 1" and trace.outputs and trace.outputs.get("status")=="confirmed":
            expected="success"
        elif trace.name=="Invalid mock customer FK" and trace.error:
            expected="error"
        else:
            continue
        for attempt in range(6):
            try:
                stored=client.read_run(trace.id)
                if stored.end_time and stored.status==expected:
                    verified[expected]={"id":str(stored.id),"url":client.get_run_url(run=stored),"status":stored.status}
                    break
            except Exception:
                pass
            time.sleep(2)
    if set(verified)!={"success","error"}:
        raise SystemExit("Could not verify both hosted statuses. Check workspace access and trace ingestion.")
    Path("acceptance/private-traces.json").write_text(json.dumps(verified,indent=2),encoding="utf8")
    print("Hosted success and error verified")


if __name__=="__main__":
    run()
