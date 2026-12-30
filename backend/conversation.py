"""Pure conversational prompts. The model never writes to a database."""
import re
import unicodedata


def normalize(text):
    return unicodedata.normalize("NFKC",text).strip().casefold().rstrip("!.,।? ")


def hindi(text,previous=False):
    return bool(re.search(r"[ऀ-ॿ]|\b(hai|haan|karo|theek|nahi|chahiye|baje|mera)\b",text)) or previous


ACK={"okay","ok","okey","ok thanks","okay thanks","alright","sure","got it","thanks","thank you",
     "ठीक है","ठीक","अच्छा","ओके","जी","theek hai","thik hai","acha","haan ji","ji"}
YES={"yes","yes please","हाँ","हां","haan","जी हाँ"}


def ask(data,hi=False):
    labels={"problem":("what’s wrong with the appliance","मशीन में क्या परेशानी है"),
            "landmark":("a landmark near your home","घर के पास की कोई पहचान"),
            "slot":("your preferred time","आपको कौन सा समय ठीक लगेगा")}
    missing=[key for key in labels if key not in data]
    if not missing:
        return "क्या यह समय पक्का कर दें? हाँ या नहीं लिखें।" if hi else "Should I book that time? Please say yes or no."
    if hi:
        question={"problem":"मशीन में क्या परेशानी है?","landmark":"घर के पास कौन सी जानी-पहचानी जगह है?",
                  "slot":"आपको कौन सा समय ठीक लगेगा?"}[missing[0]]
        return question+(" समय भी बता सकते हैं। विकल्प हैं सुबह 9 या 11, दोपहर 1 या 3, शाम 5 बजे।" if "slot" in missing else "")
    phrase=[labels[k][0] for k in missing]
    joined=", ".join(phrase[:-1])+" and "+phrase[-1] if len(phrase)>1 else phrase[0]
    return "Could you tell me "+joined+"?"+(" We visit at 9 am, 11 am, 1 pm, 3 pm or 5 pm." if "slot" in missing else "")




def acknowledge(data,hi):
    if "problem" not in data:
        return "ठीक है। पहले बताइए, मशीन में क्या परेशानी है?" if hi else "Thanks. Let’s start with the appliance. What’s going wrong with it?"
    if "landmark" not in data:
        return "ठीक है। आपके घर के पास कौन सी जगह आसानी से मिल जाएगी?" if hi else "Got it. What landmark would help the technician find your home?"
    return ask(data,hi)
