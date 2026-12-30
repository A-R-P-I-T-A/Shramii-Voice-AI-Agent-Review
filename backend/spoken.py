"""Short telephone turns. Only the scheduling graph can commit a visit."""

import re
from .conversation import normalize
from .refinements import local_fields


def language(text, previous="en"):
    t = normalize(text)
    if re.search(r"(?:in english|speak english|english please|अंग्रेजी में)", t):
        return "en"
    if re.search(r"(?:in hindi|speak hindi|hindi mein|हिंदी में)", t):
        return "hi"
    if re.search(
        r"\b(haan|han|nahi|nahin|baje|karo|karna|kal|aana|theek|kitna|chahiye|shaam|ji|mujhe|kar do|karlo|aap|hai)\b",
        t,
    ):
        return "mix"
    if re.search("[ऀ-ॿ]", t):
        return "mix" if re.search(r"[a-z]{2,}|कन्फर्म|रिशेड्यूल|कैंसल", t) else "hi"
    return (
        "en" if re.search("[a-z]{2,}", t) and t not in ("pm", "am", "ok") else previous
    )


def when(hour, lang):
    if lang == "en":
        return f"{hour % 12 or 12} {'AM' if hour < 12 else 'PM'}"
    return {
        9: "सुबह नौ बजे",
        11: "सुबह ग्यारह बजे",
        13: "दोपहर एक बजे",
        15: "दोपहर तीन बजे",
        17: "शाम पाँच बजे",
    }[hour]


def greet(job):
    name = " ".join(job["name"].split())
    appliance = {
        "washer": "washing machine",
        "fridge": "refrigerator",
        "AC": "air conditioner",
        "purifier": "water purifier",
    }.get(job["appliance"], job["appliance"])
    address = " at " + job["address"] if job.get("address") else ""
    return (
        f"Hi {name}, I'm Aisha, Shramii's AI assistant. "
        f"Can I confirm your {appliance} repair tomorrow at {when(job['hour'], 'en')}{address}? "
        "You can speak in Hindi or English."
    )


def address_request(s, t):
    raw = s.get("text", t).strip().rstrip(".?!।")
    match = re.search(
        r"(?:address|location|pata|पता|एड्रेस|लोकेशन)\s*(?:change kar(?: do)?|बदल कर|बदलकर)?\s*(?:to|is|है|:)\s+(.+)$",
        raw,
        re.I,
    )
    if (
        not match
        and not s.get("await_address")
        and not re.search(r"\b(address|location|pata|jagah)\b|पता|लोकेशन|एड्रेस", t)
    ):
        return None
    if re.fullmatch(r"(?:no|nope|nahi|नहीं|ना|नही|cancel|support|human)", t):
        return None
    if re.search(
        r"\b(?:different city|different area|another location|outside|cancel|instead of)\b|दूसरे शहर",
        t,
    ):
        return {
            "status": "handoff",
            "reason": "Please let support verify the location change before dispatch.",
        }
    candidate = match[1] if match else raw if s.get("await_address") else ""
    if re.search(r"\b(new|change|update|badal|shift)\b|बदल|चेंज", t) and not match:
        candidate = ""
    if (
        re.search(r"\b(?:north|south|central)\b", candidate, re.I)
        and s["service_area"].lower() not in candidate.lower()
    ):
        return {
            "status": "handoff",
            "reason": "A different service area needs dispatch review.",
        }
    data = (s.get("details") or s["original"]).copy()
    time = re.search(r"\b(1|3|5|9|11)\s*(am|pm)\b", t)
    if time:
        data["slot"] = int(time[1]) + (12 if time[2] == "pm" else 0)
    if not (
        5 <= len(candidate) <= 150
        and len(candidate.split()) >= 2
        and re.search(r"[a-zA-Zऀ-ॿ]", candidate)
    ) or re.fullmatch(r"(?:yes|yeah|no|confirm|हाँ|जी)(?: please| it| जी)?", t):
        return {
            "status": "address",
            "reason": "address",
            "await_address": True,
            "new_address": "",
            "pending": "",
            "details": data,
        }
    # Only an explicit response to this readback may commit the proposed address.
    data.setdefault("slot", s["original"]["slot"])
    return {
        "status": "approval",
        "reason": "address",
        "pending": "confirm",
        "new_address": candidate,
        "await_address": False,
        "details": data,
    }


def interpret(s, t):
    """Return a safe intent or leave free-form replies for the existing model."""
    t = normalize(t).replace(",", " ").replace("’", "'")
    t = " ".join(t.split())
    if re.search(r"\b(wrong (number|person)|you have the wrong|galat number|not my (booking|appointment))\b|गलत नंबर|मेरी बुकिंग नहीं", t):
        return {"status":"handoff","reason":"Sorry for the mix-up. Our team will verify the contact before proceeding."}
    correction = re.fullmatch(
        r"(?:(?:no|actually|sorry|nahi|नहीं)[,.]?\s+)?(?:my name is|call me|mera naam|मेरा नाम)\s+([a-zA-Zऀ-ॿ' -]{2,60}?)(?:\s+(?:hai|है))?[.!?।]*",
        s.get("text", t).strip(), re.I)
    if correction and "kya" not in t and "क्या" not in t and 1 <= len(correction[1].split()) <= 4 and not re.search(
        r"\b(cancel|tomorrow|later|back|after|again|reschedule|instead|at|not|never|please)\b", correction[1], re.I):
        return {"status":"clarify","reason":"name_check","proposed_name":correction[1].strip()}
    if t in ("support", "human", "मदद", "सपोर्ट", "help me", "talk to a person"):
        return {"status":"handoff","reason":"A support caller will review your request."}
    if s.get("proposed_name"):
        if t in ("yes","yes please","that's right","correct","ji","haan","haan ji","हाँ","हां","जी हाँ","1"):
            return {"status":"clarify","reason":"name_saved","preferred_name":s["proposed_name"]}
        if t not in ("support","human","मदद"):
            return {"status":"clarify","reason":"name_rejected"}
    if re.search(r"\b(who (are you calling|is this for)|what is my name|what's my name|whose (appointment|booking)|mera naam kya hai)\b|मेरा नाम क्या|किसकी बुकिंग",t):
        return {"status":"clarify","reason":"identify"}
    address = address_request(s, t)
    if address:
        return address
    t = re.sub(r"\b([ap])\s*\.\s*m\.?", r"\1m", t)
    t = re.sub(r"^(?:no|nahi|नहीं)[.।]?\s+(?=(?:can you |please )?(?:reschedule|change|move|रिशेड्यूल))", "", t)
    if re.fullmatch(r"(?:can you |please |could you )?(?:reschedule|re schedule|रिशेड्यूल)(?: it| my visit| my appointment)?(?: for another time| for a different time| कर दीजिए| कर दीजिये| kar dijiye| kar dijiye please| karna hai| करना है| please)?", t):
        t = "reschedule"
    if re.fullmatch(r"(?:yes |haan |ji |हाँ )?(?:please confirm it|confirm the appointment|that's fine|that is fine|that time works|that sounds good|kar dijiye|कन्फर्म कर दीजिए|ठीक है जी|बिल्कुल)",t):
        t = "yes"
    if t == "1" and s.get("pending") and s["pending"] != "cancel":
        t = "yes"
    if re.fullmatch(
        r"(?:can (?:you|we) |please |i want to |may i want to |no )?(?:reschedule|move|change)(?: it| my visit| my appointment)?(?: to| for)? (?:tomorrow )?(?:1|3|5|9|11) ?(?:pm|am)(?: tomorrow| please)?",
        t,
    ):
        t = re.search(r"(?:11|[1359]) ?(?:pm|am)", t)[0]

    def ask(msg):
        return {"status": "clarify", "reason": msg}

    if re.fullmatch(
        r"(?:please )?(?:speak |talk |in )?(?:english|hindi|हिंदी|अंग्रेजी)(?: please| mein| में| में बात करो)?",
        t,
    ):
        return ask("language")
    if re.fullmatch(r"(no|nope|nahi|nahin|नहीं|ना|नही)( please| thanks)?", t):
        return {
            **ask("declined"),
            "new_address": "",
            "await_address": False,
            "action": "",
            "pending": "",
            "details": s.get("original", {}).copy(),
        }
    if re.fullmatch(
        r"(?:yes|yeah|yep|yes please|yes confirm|yes that works|that works|that works for me|confirm(?: it| my visit)?|haan(?: ji)?|han|ji haan|haan kar do|theek hai|हाँ|हां|जी हाँ|जी हां|हाँ जी|पक्का कर दो|कन्फर्म कर दो|confirm kar do|yes please confirm)",
        t,
    ):
        if s.get("pending"):
            return {
                "status": "book",
                "action": s["pending"],
                "pending": "",
                "new_address": s.get("new_address", ""),
                "apply_address": bool(s.get("new_address")),
            }
        if s.get("action") == "move" and "slot" not in s.get("details", {}):
            if s.get("status") == "full":
                return {"status":"approval","reason":"keep_time","pending":"confirm",
                        "action":"confirm","details":s["original"].copy()}
            return ask("time")
        return {
            "status": "collect",
            "action": "confirm",
            "details": s.get("original", {}).copy(),
        }
    if (
        s.get("new_address")
        and s.get("pending")
        and not re.search("cancel|support|human|रद्द", t)
    ):
        return {
            "status": "address",
            "reason": "address",
            "await_address": True,
            "pending": "",
            "new_address": "",
        }
    if re.fullmatch(
        r"(please )?(cancel|cancel my (visit|appointment|booking)|cancel kar do|कैंसिल कर दो|कैंसल कर दो|रद्द कर दो|रद्द)( please)?",
        t,
    ):
        return {
            "status": "approval",
            "pending": "cancel",
            "reason": "Cancel the scheduled visit?",
        }
    if re.search(
        r"\b(inspection|visit|checking|diagnostic)\b|निरीक्षण|विजिट|इंस्पेक्शन", t
    ) and re.search("charge|fee|cost|price|kitna|कितन|चार्ज|शुल्क|फीस", t):
        from .language import retrieve

        return {
            "status": "faq",
            "evidence": retrieve("inspection fee"),
            "inspection": True,
        }
    if re.fullmatch(
        r"(?:no |nahi |नहीं |please )?(?:reschedule|re schedule|change the time|change my appointment|time change|रिशेड्यूल|रीशेड्यूल|समय बदल|टाइम चेंज|कल शाम को आना|kal shaam ko aana)(?: please| it| my appointment| kar do| karo| करना है| कर दो| करो| दो)?",
        t,
    ):
        details = s.get("details", {}).copy()
        details.pop("slot", None)
        return {"status": "collect", "action": "move", "details": details}
    clean = re.sub(
        r"^(?:(?:no|reschedule|please|to|for|tomorrow|kal|at|कल|को|शाम को|नहीं|nahi) )+",
        "",
        t,
    )
    clean = re.sub(r" (?:please|aana|आना|कर दो|kar do)$", "", clean)
    clean = clean.replace("p.m", "pm").replace("a.m", "am")
    for word, digit in [
        ("three", "3"),
        ("five", "5"),
        ("nine", "9"),
        ("eleven", "11"),
        ("one", "1"),
        ("तीन", "3"),
        ("पांच", "5"),
        ("पाँच", "5"),
        ("नौ", "9"),
        ("ग्यारह", "11"),
        ("teen", "3"),
        ("ek", "1"),
        ("एक", "1"),
        ("panch", "5"),
        ("nau", "9"),
        ("gyarah", "11"),
        ("paanch", "5"),
    ]:
        clean = re.sub(r"(?<!\S)" + word + r"(?!\S)", digit, clean)
    request = re.fullmatch(
        r"(?:(?:can|could|would) (?:you|we) )?(?:please )?(?:move|shift|change|reschedule|push)"
        r"(?: (?:my|the))?(?: appointment| booking| visit| it| time)? (?:for|to) "
        r"(?:tomorrow )?(?:the )?(?:(morning|afternoon|evening) (?:at )?)?"
        r"(11|[1359])(?::00)?(?: ?(am|pm))?(?: tomorrow)?(?: instead)?(?: please)?", clean)
    if request:
        period, value, suffix = request.groups()
        if period and not suffix:
            suffix = "am" if period=="morning" else "pm"
        if suffix:
            clean = value+" "+suffix
    clean = clean.translate(str.maketrans("०१२३४५६७८९", "0123456789"))
    clean = re.sub(r"^(?:can you (?:come|make it)|could you come|come|please come|make it|move it to|reschedule it to|reschedule it for) (?:at )?", "", clean)
    clean = re.sub(r" (?:kal|tomorrow|aa jana|aa jaana|aaiye|आ जाइए|आ जाना|कर दीजिए|कर दीजिये|kar dijiye|kar dena)$", "", clean)
    if re.fullmatch(r"(?:shaam (?:ko )?|शाम (?:को )?)?[135] (?:baje|बजे) (?:kar sakte ho kya|kar sakte hain|आ सकते हैं|aayega kya|aa sakte ho)",clean):
        clean = re.search(r"[135]",clean)[0]+" pm"
    if re.fullmatch(r"(?:keep it|keep the same time|keep my original time|original time|same time|वही समय|वही टाइम)",t):
        return {"status":"collect","action":"confirm","details":s["original"].copy()}
    if re.fullmatch(r"[135] (?:बजे|baje)", clean):
        clean = clean[0] + " pm"
    fields = local_fields(clean) if clean not in ("1", "2", "3") else None
    if (
        fields
        and "slot" in fields
        and (not clean.isdigit() or s.get("action") == "move")
    ):
        details = {**s.get("details", {}), **fields}
        if fields["slot"] == s.get("original", {}).get("slot"):
            return {"status":"approval", "reason":"keep_time", "action":"confirm",
                    "pending":"confirm", "details":details}
        return {"status":"collect", "action":"move", "details":details}
    return None


def say(r, job):
    lang = r["spoken"]

    def pick(en, hi, mix):
        return {"en": en, "hi": hi, "mix": mix}[lang]

    name = (r.get("preferred_name") or job["name"]).split()[0][:32]
    status = r["status"]
    hour = when(job["hour"], lang)
    question = pick(
        f"Does tomorrow at {hour} work for you?",
        f"कल {hour} का समय ठीक रहेगा?",
        f"कल {hour} का टाइम ठीक है?",
    )
    if status == "clarify":
        if r["reason"] == "name_check":
            candidate = r["proposed_name"]
            return pick(f"Should I call you {candidate}?", f"क्या मैं आपको {candidate} कहूँ?", f"मैं आपको {candidate} बुलाऊँ?")
        if r["reason"] == "name_saved":
            return pick(f"Thanks, {name}. ", f"धन्यवाद {name} जी। ", f"थैंक यू {name} जी। ") + question
        if r["reason"] == "name_rejected":
            return pick("Please say, my name is, followed by your name.", "कृपया अपना नाम बताइए।", "प्लीज़ अपना नाम बताइए।")
        if r["reason"] == "identify":
            who = r.get("preferred_name") or job["name"]
            return pick(f"I'm calling for {who}. ", f"यह कॉल {who} के लिए है। ", f"ये कॉल {who} के लिए है। ") + question
    if status == "approval" and r["reason"] == "keep_time":
        return pick(f"You're already booked for {hour}. Should I confirm that time?",
                    f"आपकी बुकिंग {hour} की है। क्या यह समय पक्का कर दूँ?",
                    f"आपकी बुकिंग {hour} की है। कन्फर्म कर दूँ?")
    if status=="retry" or (status=="clarify" and r["reason"]=="repeat"):
        return pick("I missed that. Say confirm, cancel, or a new time like three PM.",
                    "फिर से कहिए। पक्का करें, रद्द करें या नया समय बताइए, जैसे दोपहर तीन बजे।",
                    "फिर से बोलिए। कन्फर्म, कैंसल या नया टाइम, जैसे तीन बजे।")
    if status == "address":
        return pick(
            "What's the full new address, including a landmark?",
            "नया पूरा पता और पास की कोई पहचान बताइए।",
            "पूरा नया एड्रेस और लैंडमार्क बताइए।",
        )
    if status == "confirmed":
        tech = job["technician"]
        return pick(
            f"Thanks, {name}. You're all set. {tech} will visit tomorrow at {hour}. Have a lovely day!",
            f"धन्यवाद {name} जी। कल {hour} {tech} आपके घर आएँगे। आपका दिन अच्छा रहे।",
            f"थैंक यू {name} जी। आपकी विज़िट कन्फर्म है। {tech} कल {hour} आएँगे।",
        )
    if status == "cancelled":
        return pick(
            "I've cancelled tomorrow's visit. Thank you for letting me know.",
            "कल की बुकिंग रद्द कर दी है। धन्यवाद।",
            "कल की विज़िट कैंसल हो गई है। थैंक यू।",
        )
    if status == "approval":
        if r.get("pending") == "cancel":
            return pick(
                "Just checking, should I cancel your visit? Please say yes or no.",
                "क्या मैं कल की बुकिंग रद्द कर दूँ? हाँ या नहीं बताइए।",
                "क्या मैं विज़िट कैंसल कर दूँ? यस या नो बताइए।",
            )
        h = r["details"]["slot"]
        slot = when(h, lang) if h in (9, 11, 13, 15, 17) else str(h) + ":00"
        address = r.get("new_address") or job["address"]
        if r.get("new_address"):
            return pick(
                f"I heard {address}. Is that correct for tomorrow at {slot}?",
                f"मैंने {address} सुना। कल {slot} इसी पते पर आना है?",
                f"{address}, कल {slot}। क्या ये एड्रेस और टाइम सही हैं?",
            )

        return pick(
            f"Tomorrow at {slot}, at {address}. Shall I confirm?",
            f"कल {slot}, {address} पर। क्या मैं पक्का कर दूँ?",
            f"कल {slot}, {address} पर। कन्फर्म कर दूँ?",
        )
    if status == "answered":
        answer = r["reason"]
        if "249" in answer:
            answer = pick(
                "The inspection costs two hundred and forty-nine rupees.",
                "जाँच का शुल्क दो सौ उनचास रुपये है।",
                "इंस्पेक्शन चार्ज दो सौ उनचास रुपये है।",
            )
        return answer + " " + question
    if status == "missing" and "slot" not in r.get("details", {}):
        return pick(
            "Of course. What time tomorrow would suit you better?",
            "ठीक है। कल कितने बजे आना ठीक रहेगा?",
            "ज़रूर। कल कौन सा टाइम आपके लिए ठीक रहेगा?",
        )
    if status == "full":
        if re.findall(r"(\d{2}):00", r["reason"]) == [str(job["hour"]).zfill(2)]:
            return pick(
                f"Only your current time, {hour}, is available. Keep it, or say support to ask for another day.",
                f"सिर्फ आपका समय {hour} खाली है। पक्का करें या मदद के लिए कहें।",
                f"सिर्फ आपका टाइम {hour} फ्री है। कन्फर्म करें या सपोर्ट बोलें।")
        times = [when(int(h), lang) for h in re.findall(r"(\d{2}):00", r["reason"])]
        if times:
            return (
                pick(
                    "That time is booked. I have ",
                    "वह समय भर गया है। समय खाली है ",
                    "वो स्लॉट बुक है। फ्री टाइम है ",
                )
                + ", ".join(times)
                + pick(
                    ". Which works for you?",
                    "। कौन सा समय ठीक रहेगा?",
                    "। कौन सा टाइम ठीक है?",
                )
            )
    if status == "clarify":
        if r["reason"] == "declined":
            return pick(
                "Nothing has changed. Would you like to reschedule or cancel?",
                "बुकिंग नहीं बदली है। समय बदलना है या बुकिंग रद्द करनी है?",
                "बुकिंग सेम है। रीशेड्यूल करें या कैंसल?",
            )
        if r["reason"] == "time":
            return pick(
                "What time works for you?",
                "कितने बजे आना ठीक रहेगा?",
                "कौन सा टाइम ठीक है?",
            )
        return question
    if status == "urgent" and lang != "en":
        return "मशीन का इस्तेमाल बंद कर दें। तुरंत खतरा हो तो सुरक्षित जगह जाकर आपातकालीन सेवा को फोन करें। यह एक परीक्षण है।"
    if status == "handoff" and "location change" in r["reason"] and lang != "en":
        return "पता और समय दोनों की पुष्टि हमारी टीम करेगी। फिलहाल बुकिंग नहीं बदली है।"
    if status == "handoff" and lang != "en":
        return "मैंने आपकी बात हमारी टीम को भेज दी है। वे इसकी जाँच करेंगे। धन्यवाद।"
    if status == "stop" and lang != "en":
        return "अब आपको और कॉल नहीं आएँगे। धन्यवाद।"
    return r["reason"]
