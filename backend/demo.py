"""Guided presentation of a disposable test fixture. Never places calls."""
import argparse
import json
import os
import sys
from pathlib import Path

os.environ["SHRAMII_TEST"]="1"
args=argparse.ArgumentParser()
args.add_argument("--live",action="store_true",help="Use configured free Gemini account")
args.add_argument("--auto",action="store_true",help="Skip pauses")
options=args.parse_args()
if not options.live:
    os.environ["LANGSMITH_TRACING"]="false"
    os.environ["LANGCHAIN_TRACING_V2"]="false"
    os.environ["GOOGLE_API_KEY"]=""
else:
    from dotenv import load_dotenv
    load_dotenv()
    if not os.getenv("GOOGLE_API_KEY"):
        sys.exit("Configure the free model before live mode.")

from .graph import graph,MENU
from . import store


def scene(number,title):
    if number>1 and not options.auto:
        input("\n  Press Enter to continue  > ")
    if sys.stdout.isatty() and not options.auto:
        os.system("cls" if os.name=="nt" else "clear")
    print(f"\n  SHRAMII   /   REPAIR DESK     •     {number:02} / 05     •     SIMULATION")
    print("  "+"─"*68)
    print("  "+title.upper()+"\n")


def schedule():
    with store.transaction() as db:
        rows=db.execute((store.ROOT/"acceptance/schedule.sql").read_text(encoding="utf8")).fetchall()
        waiting=db.execute("SELECT count(*) AS n FROM waitlist WHERE status='waiting'").fetchone()["n"]
    print(f"  {rows[0]['day']}     {len(rows)} visits     {waiting} waiting\n")
    print("  TECHNICIAN      TIME      CUSTOMER       STATUS")
    for row in rows:
        print("  {technician:<15} {hour:02}:00     {customer:<14} {status}".format(**row))


def call(cid,replies):
    state={"customer":cid,"transcript":[{"agent":MENU}],"human":False}
    print("  "+MENU)
    for text in replies:
        print(f"\n  Demo {cid}  /  {text or '[no answer]'}")
        state=graph.invoke({**state,"text":text})
        print("  Agent   /  "+state["reason"])
        if state["human"]:
            break
    if state.get("details"):
        print(json.dumps(state["details"],ensure_ascii=False,indent=2))
    if state.get("evidence"):
        print("  Retrieved  / ",state["evidence"])
    return state


store.reset()
scene(1,"Tomorrow's appointments")
schedule()
scene(2,"Detail collection" if options.live else "Contradiction and human handoff")
if options.live:
    result=call(1,["1","मशीन खराब है, लाल गेट के पास, सुबह 9 बजे"])
    if result["status"]!="confirmed":
        sys.exit("Confirmation did not complete. Review the actual outcome above.")
else:
    call(1,["1","Actually, I will not be home"])
scene(3,"Cancellation and standby allocation")
call(2,["2"])
schedule()
scene(4,"Knowledge and human review")
questions=["How much will the repair cost?"]
if options.live:
    questions.insert(0,"What is the inspection fee?")
call(3,questions)
doc=store.logs.find_one({"customer":3,"human":True})
print("\n  MongoDB  /  conversations.find({human:true})")
print(json.dumps(doc,default=str,ensure_ascii=False,indent=2))
scene(5,"Recorded integration results")
for i,item in enumerate(json.loads(Path("submission/results.json").read_text(encoding="utf8")),1):
    print(f"  {i:02}   {item['status']:<14} {' → '.join(item['inputs']) or '[no answer]'}")
print("\n  Source  /  submission/results.json    •    Run python -m tests.check to refresh.")
