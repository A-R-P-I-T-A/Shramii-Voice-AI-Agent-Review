"""Only this separate callback listener may be exposed via an HTTPS reverse proxy."""

import os, re, hashlib
from urllib.parse import parse_qsl
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from twilio.request_validator import RequestValidator
from twilio.twiml.voice_response import VoiceResponse
from twilio.rest import Client
from . import store


def enabled():
    return (
        not os.getenv("STUDIO_PUBLIC_ORIGIN")
        and os.getenv("CALLS_ENABLED", "false").lower() == "true"
        and all(
            os.getenv(k)
            for k in (
                "TWILIO_ACCOUNT_SID",
                "TWILIO_AUTH_TOKEN",
                "TWILIO_FROM",

            )
        )
        and (verified_mode() or bool(os.getenv("CALL_ALLOWLIST")))
        and os.getenv("VOICE_PUBLIC_URL", "").startswith("https://")
    )


def verified_mode():
    return os.getenv("CALL_RECIPIENTS") == "twilio_verified"


def normalize(phone):
    if not isinstance(phone, str):
        raise ValueError("Enter a valid mobile number.")
    number = re.sub(r"[\s()\-]", "", phone)
    if re.fullmatch(r"0?[6-9][0-9]{9}", number):
        number = "+91" + number[-10:]
    elif re.fullmatch(r"91[6-9][0-9]{9}", number):
        number = "+" + number
    if not re.fullmatch(r"\+[1-9][0-9]{7,14}", number) or (
        number.startswith("+91") and not re.fullmatch(r"\+91[6-9][0-9]{9}", number)
    ):
        raise ValueError("Enter a 10-digit Indian mobile or include the country code with +.")
    if number == os.getenv("TWILIO_FROM"):
        raise ValueError("Enter the recipient’s number, not the outgoing line.")
    return number


def allowed(phone):
    if not enabled() or not phone or normalize(phone) != phone:
        return False
    if not verified_mode():
        return phone in [n.strip() for n in os.environ["CALL_ALLOWLIST"].split(",")]
    from twilio.http.http_client import TwilioHttpClient
    client = Client(os.environ["TWILIO_ACCOUNT_SID"], os.environ["TWILIO_AUTH_TOKEN"],
                    http_client=TwilioHttpClient(timeout=6))
    try:
        matches = client.outgoing_caller_ids.list(phone_number=phone, limit=1)
    except Exception:
        raise ValueError("Could not verify this number with Twilio. Retry or use simulation.") from None
    return any(item.phone_number == phone for item in matches)


def url(path):
    return os.environ["VOICE_PUBLIC_URL"].rstrip("/") + path


def prompt(cid, index, message, done=False):
    response = VoiceResponse()
    lang = "hi-IN" if re.search("[ऀ-ॿ]", message) else "en-IN"
    if done:
        response.say(message, language=lang)
        response.hangup()
    else:
        g = response.gather(
            input="dtmf speech",
            num_digits=1,
            timeout=6,
            speech_timeout=1,
            speech_model="deepgram_nova-3",
            language="multi",
            action=url(f"/voice/{cid}/{index}"),
            action_on_empty_result=True,
        )
        g.say(message, language=lang)
    return str(response)


def reserve_call(db,phone):
    # Persist the rate ledger across restarts and, for live Studio, service dates.
    ledger="studio_contact.call_attempts" if store.schema.startswith("studio_") and store.schema[7:].isdigit() else "call_attempts"
    digest=hashlib.sha256(phone.encode()).hexdigest()
    db.execute(f"LOCK TABLE {ledger} IN SHARE ROW EXCLUSIVE MODE")
    db.execute(f"DELETE FROM {ledger} WHERE attempted<now()-interval '2 days'")
    if db.execute(f"SELECT count(*) AS n FROM {ledger} WHERE phone_hash=%s AND attempted>now()-interval '1 hour'",(digest,)).fetchone()["n"]>=2:
        raise ValueError("Call limit reached for this number. Use simulation or contact support.")
    if db.execute(f"SELECT count(*) AS n FROM {ledger} WHERE attempted>now()-interval '1 day'").fetchone()["n"]>=12:
        raise ValueError("Trial call budget reached. Use simulation.")
    db.execute(f"INSERT INTO {ledger}(phone_hash) VALUES(%s)",(digest,))


def dial(cid, phone):
    if not allowed(phone) or phone == os.getenv("TWILIO_FROM"):
        raise ValueError("Calls disabled")
    from .spoken import greet

    with store.transaction() as db:
        job = db.execute(
            "SELECT name,appliance,hour,w.address FROM customers c JOIN final_schedule v ON c.id=v.customer JOIN work_orders w ON w.customer=c.id WHERE c.id=%s AND w.phone=%s AND NOT opted_out AND NOT w.hold AND NOT EXISTS(SELECT FROM suppressed WHERE phone=w.phone)",
            (cid,phone),
        ).fetchone()
        if not job:
            raise ValueError("No eligible appointment")
        reserve_call(db,phone)
    from twilio.http.http_client import TwilioHttpClient
    call = Client(
        os.environ["TWILIO_ACCOUNT_SID"], os.environ["TWILIO_AUTH_TOKEN"],
        http_client=TwilioHttpClient(timeout=8)
    ).calls.create(
        to=phone,
        from_=os.environ["TWILIO_FROM"],
        twiml=prompt(
            cid,
            0,
            greet(job),
        ),
        status_callback=url(f"/status/{cid}/0"),
        status_callback_event=["completed"],
        timeout=25,
    )
    return call.sid


class Callback(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(5)

    def log_message(self, *args):
        pass

    def do_POST(self):
        from . import studio

        match = re.fullmatch(r"/(status|voice)/(\d+)/(\d+)", self.path)
        try:
            lengths=self.headers.get_all("Content-Length",[])
            size=int(lengths[0]) if len(lengths)==1 and lengths[0].isdigit() else 0
            if (not enabled() or not match or not 0<size<32768 or self.headers.get("Transfer-Encoding")
                or self.headers.get("Content-Type","").split(";",1)[0].strip().lower()!="application/x-www-form-urlencoded"):
                return self.send_error(403)
            pairs=parse_qsl(self.rfile.read(size).decode(),keep_blank_values=True,max_num_fields=100)
            form=dict(pairs)
            if len(form)!=len(pairs):
                return self.send_error(403)
        except (ValueError,UnicodeError):
            return self.send_error(403)
        validator = RequestValidator(os.environ["TWILIO_AUTH_TOKEN"])
        if not validator.validate(
            url(self.path), form, self.headers.get("X-Twilio-Signature", "")
        ):
            return self.send_error(403)
        kind, cid, index = match.groups()
        cid, index = int(cid), int(index)
        xml = "<Response/>"
        with studio.lock:
            with store.transaction() as db:
                w = db.execute(
                    "SELECT * FROM work_orders WHERE customer=%s FOR UPDATE", (cid,)
                ).fetchone()
                if (
                    not w
                    or not w["sid"]
                    or w["sid"] != form.get("CallSid")
                    or not w["phone"]
                    or form.get("To") != w["phone"]
                    or w["hold"]
                ):
                    return self.send_error(409)
                if kind == "status":
                    db.execute(
                        "UPDATE work_orders SET sid=null WHERE customer=%s", (cid,)
                    )
                elif w["next_turn"] == index:
                    db.execute(
                        "UPDATE work_orders SET next_turn=next_turn+1 WHERE customer=%s",
                        (cid,),
                    )
                else:
                    return self.send_error(409)
            if kind == "voice":
                result = studio.turn(
                    cid,
                    form.get("Digits") or form.get("SpeechResult", ""),
                    telephone=True,
                )
                done = result["status"] in studio.web.closed
                if index >= 7 and not done:
                    with store.transaction() as db:
                        studio.ticket(db, cid, "Call turn limit reached")
                    result["reason"] = (
                        "I’ll leave this with our support team. Thank you."
                    )
                    done = True
                xml = prompt(cid, index + 1, result["reason"], done)
            elif w["next_turn"] == 0:
                studio.turn(cid, "")
            elif w["channel"] not in studio.web.closed:
                with store.transaction() as db:
                    studio.ticket(db, cid, "Call ended before confirmation")
        self.send_response(200)
        self.send_header("Content-Type", "text/xml")
        self.end_headers()
        self.wfile.write(xml.encode())


def listen():
    ThreadingHTTPServer(("127.0.0.1", 8791), Callback).serve_forever()
