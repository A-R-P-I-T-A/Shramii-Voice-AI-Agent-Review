"""Optional publishing tools: reportlab and pypdfium2."""
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.colors import HexColor
import pypdfium2 as pdf
from pathlib import Path

ink, teal, red = "#122D42","#006F68","#A34126"


def label(x,y,value,size=12,color=ink,bold=False,width=800):
    font="Helvetica-Bold" if bold else "Helvetica"
    assert c.stringWidth(value,font,size)<=width,value
    c.setFillColor(HexColor(color))
    c.setFont(font,size)
    c.drawString(x,620-y,value)


def box(x,y,title,a,b,accent=teal):
    c.setFillColor(HexColor("#EDF5F4" if accent==teal else "#FDF1EB"))
    c.roundRect(x,620-y-92,240,92,9,fill=1,stroke=0)
    label(x+14,y+24,title,14,accent,True,212)
    label(x+14,y+48,a,11,width=212)
    label(x+14,y+66,b,11,width=212)


def arrow(x,y,dx,dy):
    c.setStrokeColor(HexColor(teal))
    c.setLineWidth(1.6)
    X,Y=x+dx,620-y-dy
    c.line(x,620-y,X,Y)
    u,v=dx/28,-dy/28
    for k in [-4,4]:
        c.line(X,Y,X-6*u+k*v,Y-6*v-k*u)


def page(name,title,subtitle,boxes,notes):
    global c
    path="submission/"+name+".pdf"
    c=Canvas(path,pagesize=(860,620),invariant=True)
    c.setTitle(title)
    label(42,39,"SHRAMII    /    REPAIR OPERATIONS                                     "+subtitle,11,teal,True)
    label(42,83,title,30,ink,True)
    for i,content in enumerate(boxes):
        box(42+268*(i%3),118+120*(i//3),*content)
    for x in (282,550):
        arrow(x,164,28,0)
    for x in (162,430,698):
        arrow(x,210,0,28)
    for i,(heading,first,second) in enumerate(notes):
        y=378+i*62
        label(42,y,heading,12,teal,True,150)
        label(200,y,first,12,width=620)
        label(200,y+18,second,12,width=620)
    c.setStrokeColor(HexColor("#B5CECE"))
    c.line(42,58,818,58)
    label(42,590,"ARPITA DAS     /     AI & ML INTERNSHIP",10,ink,True)
    label(640,590,"MOCK DATA     /     1 OF 1",10,teal,True)
    c.save()
    doc=pdf.PdfDocument(path)
    assert len(doc)==1
    Path(".local").mkdir(exist_ok=True)
    doc[0].render(scale=1).to_pil().save(".local/"+name+".png")


page("flow","From reply to technician schedule","IMPLEMENTED   /   TEXT SIMULATION",[
 ("01   Calling agent","Show the menu and record every reply.","Confirm or move continues to details."),
 ("02   Detail agent","Extract fault, landmark and hour.","Request only the missing fields."),
 ("03   Decision agent","Check skills, area and open blocks.","Commit an approved visit or escalate."),
 ("Direct routes","Wrong key or silence retains the visit.","Cancel and hazards skip extraction."),
 ("Knowledge and language","Retrieve FAQ facts for questions.","LangChain validates structured output."),
 ("Schedule or handoff","PostgreSQL enforces one active slot.","Urgent or unclear cases open tickets.",red)
],[
 ("Conversation","LangGraph carries the customer ID, transcript, action, details and status across turns.","Clarifications return to the simulator. A human handoff ends the current call."),
 ("Availability","Offer alternatives for a full slot. Ask for approval before changing the hour.","On release, assign the earliest eligible standby with a pre-approved time in the same transaction."),
 ("Audit","MongoDB saves each turn with the transcript, extracted fields and one-line decision reason.","An unknown repair price triggers human review. The simulator makes no real calls.")
])
page("integration","Connecting a booking platform","PROPOSED   /   PRODUCTION DESIGN",[
 ("01   Booking API","GET /visits?date=tomorrow","Map visit, customer and technician IDs."),
 ("02   Voice provider","POST /calls with an idempotency key.","Send only the approved menu."),
 ("03   Webhook inbox","POST /events for replies and delivery.","Verify signature, timestamp and ID."),
 ("Versioned write","PATCH /visits/{id} with If-Match.","Refetch on conflict and ask again."),
 ("Delivery tracking","Store pending and delivered states.","Retry temporary failures three times."),
 ("Durable routing","Acknowledge after event persistence.","Route hazards to a responder first.",red)
],[
 ("PostgreSQL","Lock visits, check technicians against customers and refill from waitlist in one transaction.","Write call_responses before routing. Commit tickets and an outbox alongside schedule changes."),
 ("MongoDB","Project transcript, structured fields and reasons into conversations using a unique event ID.","Replay unsaved projections from the outbox. Redact personal identifiers in traces."),
 ("Failure policy","Escalate missing facts, failed model calls and exhausted retries. Never cancel on failed delivery.","Page a backup for unacknowledged hazards. Company responders cannot replace emergency services.")
])
