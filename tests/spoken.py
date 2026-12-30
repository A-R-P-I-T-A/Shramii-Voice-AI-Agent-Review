import os, unittest
from unittest.mock import patch
from xml.etree import ElementTree
from backend import studio as s, store, voice
from backend.spoken import greet


@patch.dict(
    os.environ, {"GOOGLE_API_KEY": "", "VOICE_PUBLIC_URL": "https://example.invalid"}
)
class Spoken(unittest.TestCase):
    def setUp(self):
        store.schema = "test_speech"
        store.logs = store.mongo[store.schema].conversations
        s.web.reset()
        s.setup()
        self.cid = s.create(
            dict(
                name="Rohan Demo",
                address="Test Lane",
                problem="Washer leaking",
                landmark="Red Gate",
                hour=17,
                area="Central",
                appliance="washer",
            )
        )

    def say(self, text):
        return s.turn(self.cid, text, telephone=True)

    def test_greeting(self):
        g = greet(dict(name="Rohan Test", appliance="washer", hour=17))
        for part in ["Rohan", "washing machine", "5 PM", "AI assistant"]:
            self.assertIn(part, g)
        gather = ElementTree.fromstring(voice.prompt(self.cid, 0, g)).find("Gather")
        self.assertEqual(gather.attrib["language"], "multi")
        self.assertEqual(gather.attrib["speechModel"], "deepgram_nova-3")

    def test_switch(self):
        self.assertEqual(self.say("No, reschedule.")["status"], "missing")
        self.assertEqual(self.say("Kal shaam ko aana")["spoken"], "mix")
        r = self.say("कल तीन बजे आना")
        self.assertEqual(r["status"], "approval")
        self.assertEqual(r["spoken"], "hi")
        r = self.say("Yes, please.")
        self.assertEqual(r["status"], "confirmed")
        self.assertIn("3 PM", r["reason"])

    def test_hinglish(self):
        self.assertIn("उनचास", self.say("Inspection charge kitna hai?")["reason"])
        self.assertEqual(self.say("Nahi, reschedule kar do")["status"], "missing")
        self.assertEqual(self.say("Kal shaam teen baje aana")["status"], "approval")
        self.assertEqual(self.say("हाँ जी")["status"], "confirmed")

    def test_no(self):
        self.assertEqual(self.say("No")["status"], "clarify")
        self.assertEqual(self.say("Cancel my booking")["status"], "approval")
        self.assertEqual(self.say("नहीं")["status"], "clarify")
        self.assertEqual(self.say("हाँ")["status"], "confirmed")

    def test_safety(self):
        self.assertEqual(self.say("No, reschedule. I smell smoke")["status"], "urgent")

    def test_combined_change(self):
        self.assertEqual(
            self.say("May I want to reschedule to 3PM tomorrow.")["status"], "approval"
        )
        self.assertEqual(
            self.say(
                "Yeah. Please do 3PM tomorrow. Change my address to another location."
            )["status"],
            "handoff",
        )
        job = next(j for j in s.state()["jobs"] if j["customer"] == self.cid)
        self.assertTrue(job["blocked"])
        self.assertEqual(job["hour"], 17)

    def test_readback(self):
        import time

        started = time.perf_counter()
        for phrase, expected in [
            ("May I want to reschedule to 3PM tomorrow.", "approval"),
            (
                "Yeah. Please do 3PM tomorrow. Change my address to NIT Silchar Main Gate.",
                "approval",
            ),
            ("Confirm it.", "confirmed"),
        ]:
            r = self.say(phrase)
            self.assertEqual(r["status"], expected)
            self.assertIn("3 PM", r["reason"])
            self.assertEqual(r["metrics"]["model_calls"], 0)
            if "address" in phrase:
                self.assertIn("NIT Silchar Main Gate", r["reason"])
                self.assertEqual(self.current()["address"], "Test Lane")
        print(
            "Three turns including readback and writes (ms)",
            round((time.perf_counter() - started) * 1000),
        )
        self.assertEqual(self.current()["address"], "NIT Silchar Main Gate")
        self.assertEqual(self.current()["hour"], 15)

    def current(self):
        return next(j for j in s.state()["jobs"] if j["customer"] == self.cid)

    def test_address_no(self):
        self.assertEqual(self.say("Change my address")["status"], "address")
        self.assertIn("Garden Lane", self.say("12 Garden Lane")["reason"])
        self.say("No")
        self.assertEqual(self.current()["address"], "Test Lane")

    def test_address_hindi(self):
        self.say("पता बदलना है")
        self.assertIn("लाल गेट", self.say("मंदिर के पास लाल गेट")["reason"])
        self.assertEqual(self.say("हाँ")["status"], "confirmed")
        self.assertEqual(self.current()["address"], "मंदिर के पास लाल गेट")

    def test_names_separate(self):
        other=s.create(dict(name="Asha Roy",address="Lake Road",problem="AC leaking",
            landmark="Oak gate",hour=15,area="Assam",appliance="AC"))
        a=s.turn(other, "Who are you calling?", telephone=True)
        self.assertIn("Asha Roy",a["reason"])
        self.assertNotIn("Rohan",str(a["transcript"]))
        self.assertIn("Meera",s.turn(other,"My name is Meera",telephone=True)["reason"])
        self.assertIn("Meera",s.turn(other,"Yes",telephone=True)["reason"])
        self.assertIn("Meera",s.turn(other,"Confirm",telephone=True)["reason"])
        self.assertIn("Rohan",self.say("Confirm")["reason"])

    def test_same_time(self):
        self.assertEqual(self.say("Reschedule कर दीजिए.")["status"],"missing")
        self.assertEqual(self.say("पांच बजे.")["status"],"approval")
        self.assertEqual(self.say("हाँ जी")["status"],"confirmed")

    def test_wrong_person(self):
        self.assertEqual(self.say("Wrong number")["status"],"handoff")

    def test_conversation(self):
        self.assertEqual(self.say("No. Can you reschedule it for another time?")["status"],"missing")
        self.assertEqual(self.say("Can you come at three PM tomorrow?")["status"],"approval")
        self.assertEqual(self.say("Yes that's fine")["status"],"confirmed")

    def test_evening_request(self):
        response = self.say("Could we shift my appointment to the evening at five instead please?")
        self.assertEqual(response["status"],"approval")
        self.assertEqual(response["metrics"]["model_calls"],0)
        self.assertEqual(response["details"]["slot"],17)

    def test_flash_fallback(self):
        from backend import language
        def fake(system, text, schema, metrics, model):
            if model == language.VOICE_MODEL:
                raise TimeoutError()
            return {"parsed": language.Details(intent="move",slot=15)}
        with patch.object(language,"provider",side_effect=fake), patch.object(language,"cooldown_until",0):
            metrics={"model_calls":0}
            result=language.voice_response("test","move please",language.Details,metrics)
            self.assertEqual(result["parsed"].slot,15)
            self.assertEqual(metrics["model"],language.MODEL)
