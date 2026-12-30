"""Manually resume only the recorded, failed partial-details experiment."""
import os,json
from pathlib import Path
os.environ["LANGSMITH_TRACING"]="false"
from backend.main import store, graph
store.schema='review_natural'
store.logs=store.mongo[store.schema].conversations
state=store.logs.find_one({"customer":4},{"_id":0},sort=[("$natural",-1)])
assert state["status"]=="missing" and not state.get("details")
with store.transaction() as db:
    assert db.execute("SELECT status FROM visits WHERE customer=4").fetchone()["status"]=="pending"
for text in ["My washing machine shakes violently during the spin cycle","ok thanks"]:
    state=graph.invoke({**state,"text":text})
    print(state["status"],state.get("details"),state["reason"])
assert state["status"]=="missing" and state["details"]["problem"]
Path("acceptance/resumed.json").write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding="utf8")
