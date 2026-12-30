"""Optional real-model checks. Deliberately use a separate schema and no hosted traces."""
import os,json
os.environ["LANGSMITH_TRACING"]="false"
from backend.main import simulate,store
from pathlib import Path
store.schema="review_natural"
store.logs=store.mongo[store.schema].conversations
store.reset()
records=[]
for cid,replies in [
    (1,["I would love to keep tomorrow’s visit, the washer leaks near Blue Gate at 9 am"]),
    (2,["Please scrap my booking for tomorrow","okay","no"]),
    (3,["मेरा समय बदल दीजिए, मशीन खराब है, स्कूल के पास शाम 5 बजे","okay","हाँ"]),
    (4,["1","My washing machine shakes violently during the spin cycle","ok thanks"]),
]:
    state=simulate(cid,replies)
    records.append(dict(customer=cid,transcript=state["transcript"],details=state.get("details"),intent=state.get("intent"),status=state["status"]))
    Path("acceptance/natural.json").write_text(json.dumps(records,ensure_ascii=False,indent=2),encoding="utf8")
assert records[0]["status"]=="confirmed"
assert records[1]["status"]=="clarify"
assert records[2]["status"]=="confirmed"
assert records[3]["status"]=="missing" and records[3]["details"].get("problem")
