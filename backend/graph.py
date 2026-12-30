import re
from .intent import interrupt
from .security import injection
from time import monotonic
from .refinements import vague, clarify, slots, local_fields
from typing import TypedDict
from langgraph.graph import StateGraph, START, END
from . import store, language
from .conversation import normalize, ACK, YES, ask, hindi, acknowledge
from .reliability import event

MENU = "Press 1 to confirm tomorrow’s visit, 2 to cancel, 3 to reschedule."
SAFETY = "Stop using the appliance. If there is immediate danger, evacuate and call emergency services. Emergency handoff simulated."


class State(TypedDict,total=False):
    spoken: str
    preferred_name: str
    proposed_name: str
    apply_address: bool
    new_address: str
    service_address: str
    service_area: str
    await_address: bool
    original: dict
    inspection: bool
    customer: int
    transcript: list
    text: str
    action: str
    details: dict
    status: str
    reason: str
    evidence: list
    human: bool
    hi: bool
    pending: str
    request_id: str
    route: list
    intent: str
    metrics: dict
    started: float
    decision_reason: str
    response_id: int
    followup: str
    mongo_id: str


def outcome(status,reason):
    return {"status":status,"reason":reason}


def calling(s):
    started=monotonic()
    text=normalize(s["text"])
    hi=hindi(text,s.get("hi",False))
    if s.get("spoken"):
        hi=s["spoken"]!="en"
    result=classify(s,text,hi)
    result.setdefault("proposed_name","")
    result.setdefault("inspection",False)
    result.setdefault("apply_address",False)
    result.setdefault("new_address","")
    result.setdefault("await_address",False)
    return {"hi":hi,"evidence":[],"route":["calling"],"started":started,
            "response_id":s["response_id"],"metrics":{"model_calls":0},
            "intent":result.get("action",""),"decision_reason":"","pending":result.get("pending",""),
            "details":s.get("details",{}),"followup":"","mongo_id":"",**result}


def classify(s,text,hi):
    cid, raw = s["customer"],s["text"]

    with store.transaction() as db:
        s["response_id"]=db.execute("INSERT INTO call_responses(customer,reply) VALUES(%s,%s) RETURNING id",(cid,raw or None)).fetchone()["id"]
        blocked = db.execute("SELECT opted_out FROM customers WHERE id=%s",(cid,)).fetchone()["opted_out"]
    text=text.replace("’","'")
    urgent,stop,restriction=interrupt(text)
    if urgent:
        if stop:
            with store.transaction() as db:
                db.execute("UPDATE customers SET opted_out=true WHERE id=%s",(cid,))
        return outcome("urgent",SAFETY)
    if blocked or stop:
        return outcome("stop","Opt-out recorded. No further calls.")
    if restriction:
        return outcome("handoff","Calling preference sent to support. Further calls paused pending review.")
    if injection(raw):
        return outcome("clarify","I can help only with your own repair visit. Please confirm, cancel or reschedule, or ask a repair question.")
    if not text:
        return outcome("unanswered","No answer recorded. Booking retained.")
    if s.get("spoken"):
        from .spoken import interpret
        response=interpret(s,text)
        if response:
            return response
    if re.search("not be home|not available|नहीं रहूँ|won't be home",text):
        return outcome("handoff","Thanks for letting me know. I’ll ask our team to check another time with you.")
    if re.search("maybe|after lunch|शायद",text):
        return outcome("clarify","Would 1 pm, 3 pm or 5 pm work for you tomorrow?")
    if text in ("support","human","मदद"):
        return outcome("handoff","Human assistance requested.")
    if text=="ys" and (s.get("pending") or s.get("action")):
        text="yes"
    if text in ACK or text in YES:
        if s.get("pending"):
            if text in YES:
                return {"status":"book","action":s["pending"],"pending":""}
            return {"pending":s["pending"],**outcome("approval",s["reason"])}
        if not s.get("action"):
            return outcome("clarify",MENU)
        if s.get("followup"):
            return {"followup":s["followup"],**outcome("missing",clarify(s["followup"],hi))}
        return outcome("missing",acknowledge(s.get("details",{}),hi))
    if text in ("no","नहीं","nahi") and s.get("pending"):
        return {"pending":"","action":"","details":s.get("details",{}),**outcome("clarify","No change made. "+MENU)}
    if re.search(r"\b(cost|price|fee|hours|charges?|pricing)\b|कीमत|शुल्क|दाम|समय क्या",text):
        return {"status":"faq","evidence":language.retrieve(text)}
    if text in ("2","cancel","cancel my visit","रद्द"):
        return {"action":"cancel","status":"book","pending":""}
    if text in ("1","3","confirm","reschedule","change the time","change my appointment"):
        previous=s.get("details",{}).copy()
        moving=text not in ("1","confirm")
        if moving:
            previous.pop("slot",None)
        return {"action":"move" if moving else "confirm","status":"collect","details":previous,"pending":""}
    if text.isdigit() and not (s.get("action") and text in ("9","11","13","15","17")):
        return outcome("invalid","Invalid key. "+MENU)
    key=vague(text)
    if key:
        data=s.get("details",{}).copy()
        data.pop(key,None)
        return {"details":data,"followup":key,**outcome("missing",clarify(key,hi))}
    return {"status":"parse"}


def detail(s):
    result=collect(s.copy())
    return {"metrics":s["metrics"],"route":s["route"]+["detail"],**result}


def collect(s):
    hi=s.get("hi",False)
    action=s.get("action","")
    intent="details"
    data = s.get("details",{}).copy()
    text = s["text"].strip()
    try:
        if s["status"]=="faq":
            quote = next((e for e in s["evidence"] if "inspection fee" in e.lower()),None) if s.get("inspection") else language.answer(text,s["evidence"],s["metrics"])
            return outcome("answered",quote) if quote else outcome("handoff","That information is unavailable. A human will review your question.")
        if s["status"]=="parse":
            missing=[k for k in ("problem","landmark","slot") if k not in data]
            fields=local_fields(text)
            if not fields:
                try:
                    fields=language.extract(text,action,s["metrics"],missing,voice_context={
                        "booked_hour":s.get("original",{}).get("slot"),
                        "awaiting":s.get("followup") or missing,
                        "language":s["spoken"],
                    } if s.get("spoken") else None)
                except TimeoutError:
                    raise
                except Exception:
                    from .intent import offline
                    fields=offline(text,missing)
                    if fields.get("flag")=="unclear":
                        raise
                    s["metrics"]["fallback"]="local extraction"
            intent=fields.pop("intent","details")
            flag = fields.pop("flag","normal")
            if flag=="urgent":
                return outcome("urgent",SAFETY)
            if flag=="stop":
                return outcome("stop","Opt-out recorded.")
            if flag!="normal":
                return outcome("handoff","Unclear details need human review.")
            if intent=="cancel":
                return {"pending":"cancel","intent":intent,**outcome("approval","क्या कल की बुकिंग रद्द करें? हाँ या नहीं लिखें।" if hi else "Should I cancel tomorrow’s visit? Please say yes or no.")}
            if intent=="human":
                return outcome("handoff","A support caller will review your request.")
            if s.get("spoken") and intent=="unknown":
                return outcome("clarify","repeat")
            if action and fields and intent in ("new","enquire","unknown"):
                intent="details"
            if intent in ("new","enquire"):
                return outcome("clarify","Our team can help with a new visit or check your account. Would you like to speak to someone?")
            if intent=="question":
                return {"evidence":language.retrieve(text),**outcome("handoff","I don’t have that information. I’ll ask our team to check.")}
            if intent in ("confirm","move"):
                action=intent
            if intent=="move" and "slot" not in fields:
                data.pop("slot",None)
            data.update(fields)
            for key in ("problem","landmark"):
                if key in data and vague(data[key])==key:
                    data.pop(key)
                    return {"action":action,"details":data,"followup":key,**outcome("missing",clarify(key,hi))}
    except Exception as exc:
        event("language_failure",error=type(exc).__name__)
        return outcome("retry","अभी जवाब समझ नहीं पाया। बुकिंग नहीं बदली। फिर से कोशिश करें।" if hi else "I couldn’t process that reply. Your visit hasn’t changed. Please try again or type support.")
    common={"action":action,"intent":intent,"details":data,"pending":""}
    if not action:
        return {**common,**outcome("clarify",MENU)}
    if "slot" in data:
        with store.transaction() as db:
            free = db.execute("""SELECT DISTINCT h FROM technicians t CROSS JOIN generate_series(9,17,2) h
                JOIN customers c ON c.id=%s
                WHERE t.available AND c.area=ANY(t.areas) AND c.appliance=ANY(t.skills) AND NOT EXISTS (SELECT FROM final_schedule v WHERE v.tech=t.id
                AND v.day=service_day() AND v.hour=h AND v.customer<>%s) ORDER BY h""",(s["customer"],s["customer"])).fetchall()
        hours = [row["h"] for row in free]
        if data["slot"] not in hours:
            data.pop("slot")
            return {**common,**outcome("full",slots(hours,hi))}
    missing = [x for x in ("problem","landmark","slot") if x not in data]
    if missing:
        return {**common,**outcome("missing",ask(data,hi))}
    with store.transaction() as db:
        old = db.execute("SELECT hour FROM final_schedule WHERE customer=%s",(s["customer"],)).fetchone()
    if old and old["hour"]==data["slot"] and action=="move":
        if s.get("spoken"):
            return {**common, "pending":"confirm", **outcome("approval","keep_time")}
        data.pop("slot")
        return {**common,**outcome("missing","अभी यही समय तय है। दूसरा समय बताइए।" if hi else "That’s your current time. What other time would suit you?")}
    if old and old["hour"]!=data["slot"]:
        return {**common,"pending":action,**outcome("approval",f"क्या समय {data['slot']}:00 कर दें? हाँ या नहीं लिखें।" if hi else f"Move your visit to {data['slot']}:00? Please say yes or no.")}
    return {**common,"status":"book"}


def decision(s):
    if s["status"]=="stop":
        with store.transaction() as db:
            db.execute("UPDATE customers SET opted_out=true WHERE id=%s",(s["customer"],))
    if s["status"]=="book":
        status,reason=store.book(s["customer"],s["action"],s.get("details",{}),address=s.get("new_address") if s.get("apply_address") else None)
        if s.get("hi") and status=="confirmed":
            name=reason.split(" will visit")[0]
            reason=f"कल {name} {s['details']['slot']}:00 बजे आएँगे। समय पक्का हो गया है।"
        if s.get("hi") and status=="cancelled":
            reason="आपकी कल की बुकिंग रद्द कर दी गई है।"
        return outcome(status,reason)
    return {"status":s["status"]}


def handoff(s):
    with store.transaction() as db:
        db.execute("INSERT INTO tickets(customer,priority,reason) VALUES(%s,%s,%s)",
                   (s["customer"],s["status"],s["reason"]))
    return {"human":True}


def audit(s):
    transcript = s["transcript"]+[{"customer":s["text"],"agent":s["reason"]}]
    route=s["route"]+["decision"]+(["handoff"] if s.get("human") else [])+["audit"]
    event("turn",request=s.get("request_id"),route=route,status=s["status"])
    reason={"confirmed":"Eligible technician and available block verified before commit.",
            "cancelled":"Cancellation authorized. Checked eligible standby requests in FIFO order.",
            "urgent":"Safety interrupt took priority over appointment processing.",
            "full":"No eligible capacity at the requested hour. Existing booking retained.",
            "missing":"Required visit information is still missing or ambiguous.",
            "retry":"Language service unavailable. Appointment unchanged.",
            "approval":"Change requires explicit consent.",
            "answered":"Returned an exact quote from retrieved company information."}.get(s["status"],s["reason"])
    metrics={**s["metrics"],"graph_to_audit_ms":round((monotonic()-s["started"])*1000,1)}
    values={"transcript":transcript,"route":route,"decision_reason":reason,"metrics":metrics}
    document={**s,**values}
    document.pop("started",None)
    insert=store.logs.insert_one(document)
    return {**values,"mongo_id":str(insert.inserted_id)}


builder = StateGraph(State)
for node in (calling,detail,decision,handoff,audit):
    builder.add_node(node)
builder.add_edge(START,"calling")
builder.add_conditional_edges("calling",lambda s:"detail" if s["status"] in ("parse","collect","faq") else "decision",["detail","decision"])
builder.add_edge("detail","decision")
builder.add_conditional_edges("decision",lambda s:"handoff" if s["status"] in ("urgent","handoff") else "audit",["handoff","audit"])
builder.add_edge("handoff","audit")
builder.add_edge("audit",END)
graph = builder.compile()
