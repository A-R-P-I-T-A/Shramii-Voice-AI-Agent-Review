"""Conversation rules that need no provider call."""
import re
from .conversation import normalize


def vague(text):
    text=normalize(text).replace("’","'")
    if re.fullmatch(r"(?:(?:it|washer|machine|washing machine|the machine) )?(?:doesn't work|does not work|not working|isn't working|is not working|broken|kaam nahi kar rahi|काम नहीं कर रही|काम नहीं करता)",text):
        return "problem"
    if re.fullmatch(r"(?:(?:near|by|beside|opposite|at) )?(?:the |a )?(?:school|market|temple|park|hospital|स्कूल|मंदिर|बाज़ार)(?: ke paas| के पास)?",text):
        return "landmark"


def clarify(key,hi):
    if key=="problem":
        return ("मशीन चालू नहीं होती, बीच में रुकती है या कुछ और हो रहा है?" if hi else
                "Does it fail to turn on, stop halfway through a cycle, or do something else?")
    return ("कौन सा स्कूल या इलाका है? नाम बता देंगे तो पता ढूँढने में मदद मिलेगी।" if hi else
            "Which school or locality is it? A specific name will help us find you.")


def slots(hours,hi):
    if not hours:
        return "कल समय खाली नहीं है। हमारी टीम मदद कर सकती है।" if hi else "Tomorrow is full. Would you like to speak with our team?"
    choices=", ".join(f"{h:02}:00" for h in hours)
    return f"वह समय भर गया है। इनमें से कौन सा समय ठीक रहेगा? {choices} IST" if hi else f"That time is taken. Would one of these work for you? {choices} IST"


def local_fields(text):
    """Unambiguous corrections, named landmarks and explicit exact hours."""
    normalized=normalize(text)
    match=re.fullmatch(r"(?:(?:actually|instead|sorry|make it|change it to|at|कल|शाम|सुबह|shaam|subah)[ ,]*)*(0?9|11|13|15|17|1|3|5)(?::00)? *(am|pm|बजे|baje)?(?: instead)?",normalized)
    if match:
        hour=int(match[1])
        if hour in (1,3,5) and (match[2]=="pm" or "शाम" in normalized or "shaam" in normalized):
            hour+=12
        if hour in (9,11,13,15,17) and not (match[2]=="am" and hour>11 or match[2]=="pm" and hour<=11):
            return {"slot":hour}
    if re.fullmatch(r"(?:near |by |beside |opposite )?[a-z ]{2,40}(?:school|hospital|gate|temple|park)",normalized):
        return {"landmark":text.strip()}
    return None
