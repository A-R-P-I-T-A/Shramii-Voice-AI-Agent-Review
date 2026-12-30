"""High priority interruptions and conservative, offline slot filling."""

import re
from .conversation import normalize


def interrupt(text):
    t = normalize(text).replace("’", "'")
    restriction = re.search(
        r"(?:do not call|don't call|never call|stop calling|फोन मत|call mat).*(?:before|until|after|today|tomorrow|आज|कल|बजे)|(?:आज|कल).*फोन मत",
        t,
    )
    stop = not restriction and bool(
        re.search(
            r"\b(?:do not call|don't call|never call|stop calling|call mat|unsubscribe)\b|फोन मत|कॉल मत",
            t,
        )
    )
    hazard = re.sub(r"\bfire station\b", "", t)
    hazard = re.sub(
        r"\b(?:no|without)\s+(?:smoke|burning smell|sparks?|fire)(?: or (?:smoke|burning smell|sparks?|fire))*\b",
        "",
        hazard,
    )
    urgent = bool(
        re.search(
            r"\b(?:burning|smoke|fire|sparks?|sparking|shock|shocks|jalne)\b|जलने|धुआ|धुआँ|चिंगारी",
            hazard,
        )
    )
    return urgent, stop, bool(restriction)


def offline(text, missing):
    t = normalize(text)
    if re.search(
        r"\b(?:actually|maybe|not home|cancel|instead|or|not available)\b|शायद", t
    ):
        return {"flag": "unclear"}
    fields = {}
    time = re.search(
        r"(?:(?:at|सुबह|शाम|subah|shaam)\s+)?\b(0?9|11|13|15|17|1|3|5)(?::00)?\s*(am|pm|बजे|baje)(?!\w)",
        t,
    )
    if time:
        h = int(time[1])
        if time[2] == "pm" or "शाम" in t or "shaam" in t:
            h += 12
        if h in (9, 11, 13, 15, 17) and not (time[2] == "am" and h > 11):
            fields["slot"] = h
        t = t[: time.start()].strip(" ,")
    loc = re.search(r"(?:^|\s|,)(?:near|opposite|beside|by)\s+(.+)$", t)
    if not loc:
        loc = re.search(
            r"(?:^|,|घर |ghar )\s*([^,]+?)\s+(?:के पास|ke paas|ke opposite)$", t
        )
    if loc:
        fields["landmark"] = loc[1].strip()
        t = t[: loc.start()].strip(" ,")
    if re.search(
        r"leak|cooling|बंद|लीक|खराब|noise|noisy|ठंडा|आवाज़|vibrat|पानी|won't start", t
    ):
        fields["problem"] = t
    elif (
        missing == ["landmark"]
        and t
        and not fields
        and len(t.split()) <= 5
        and "?" not in text
    ):
        fields["landmark"] = t
    return fields or {"flag": "unclear"}
