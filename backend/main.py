import argparse
import json
import os
from dotenv import load_dotenv
load_dotenv()
from . import store
from .graph import MENU, graph


def simulate(cid, replies=None):
    with store.transaction() as db:
        row = db.execute("SELECT opted_out FROM customers WHERE id=%s",(cid,)).fetchone()
        if not row or row["opted_out"]:
            print("Skipped. No contact permitted.")
            return {"status":"skipped"}
    print(f"[SIMULATED] Customer {cid} | {MENU}")
    state = {"customer":cid,"transcript":[{"agent":MENU}],"human":False}
    source = iter(replies) if replies is not None else iter(lambda:input("> "),"/exit")
    for reply in source:
        state = graph.invoke({**state,"text":reply},config={"run_name":f"Visit {cid}"})
        print(state["status"],state["reason"])
        if state["human"] or state["status"] in ("confirmed","cancelled","stop","unanswered"):
            break
    return state


def schedule():
    with store.transaction() as db:
        for row in db.execute((store.ROOT/"acceptance/schedule.sql").read_text(encoding="utf-8-sig")):
            print(*row.values())


def main():
    parser = argparse.ArgumentParser(description="Simulated repair visits. Mock inputs only.")
    parser.add_argument("mode",choices=["reset","call","batch","schedule","tickets","live"])
    parser.add_argument("customer",type=int,nargs="?",default=1,choices=range(1,15))
    args = parser.parse_args()
    if args.mode=="reset":
        store.reset()
    elif args.mode=="call":
        simulate(args.customer)
    elif args.mode=="schedule":
        schedule()
    elif args.mode=="tickets":
        for item in store.logs.find({"human":True}):
            print(json.dumps(item,default=str,ensure_ascii=False))
    elif args.mode=="live":
        from .language import extract, answer, retrieve
        for text in ["Washer leaking near Blue Gate at 9 am","मशीन खराब है, लाल गेट के पास, सुबह 9 बजे"]:
            fields = extract(text)
            print(fields)
            assert fields.get("problem") and fields.get("landmark") and fields.get("slot")==9
        question = "What is the inspection fee?"
        assert answer(question,retrieve(question))=="The inspection fee is INR 249."
    else:
        with store.transaction() as db:
            ids = db.execute("""SELECT customer FROM final_schedule JOIN customers ON id=customer
                WHERE day=service_day() AND NOT opted_out AND status='pending' ORDER BY customer""").fetchall()
        for row in ids:
            simulate(row["customer"])
        schedule()


if __name__=="__main__":
    main()
