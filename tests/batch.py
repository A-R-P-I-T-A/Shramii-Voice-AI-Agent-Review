"""Drive the actual batch mode with ten synthetic no-answer inputs."""
import os,sys,json
from pathlib import Path
os.environ["LANGSMITH_TRACING"]="false"
from backend.main import main,store
store.schema="review_batch"
store.logs=store.mongo[store.schema].conversations
store.reset()
sys.argv=["backend.main","batch"]
main()
with store.transaction() as db:
    rows=db.execute("SELECT customer,reply FROM call_responses ORDER BY customer").fetchall()
    count=db.execute("SELECT count(*) AS n FROM final_schedule").fetchone()["n"]
assert rows==[{"customer":n,"reply":None} for n in range(1,11)]
assert count==10 and store.logs.count_documents({"status":"unanswered"})==10
assert all(x["transcript"][0]["agent"]=="Press 1 to confirm tomorrow’s visit, 2 to cancel, 3 to reschedule." for x in store.logs.find())
print("10 menus, 10 unanswered SQL records, 10 saved MongoDB turns, 10 visits retained.")
