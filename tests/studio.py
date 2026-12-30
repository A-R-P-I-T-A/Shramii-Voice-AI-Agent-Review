import os, unittest
from unittest.mock import patch
from backend import studio as s
from backend import store, voice


class Workflow(unittest.TestCase):
    def setUp(self):
        store.schema = "studio_test"
        store.logs = store.mongo[store.schema].conversations
        s.web.reset()
        s.setup()

    def book(self, **kw):
        return s.create(
            dict(
                name=kw.pop("name","Test Customer"),
                address="44 Demo Lane",
                area="Assam",
                appliance="AC",
                problem="AC leaking",
                landmark="Fire Station",
                hour=17,
                **kw,
            )
        )

    def job(self, cid):
        return next(j for j in s.state()["jobs"] if j["customer"] == cid)

    @patch.dict(os.environ, {"GOOGLE_API_KEY": ""})
    def test_lifecycle(self):
        cid = self.book()

        def advance():
            j = self.job(cid)
            s.action(dict(op="next", customer=cid, tech=j["tech"], phase=j["phase"]))

        with self.assertRaises(ValueError):
            advance()
        self.assertEqual(s.turn(cid, "1")["status"], "confirmed")
        s.turn(cid, "3")
        self.assertEqual(s.turn(cid, "3 pm")["status"], "approval")
        s.turn(cid, "yes")
        self.assertEqual(self.job(cid)["hour"], 15)
        for phase in s.phases[1:]:
            advance()
            self.assertEqual(self.job(cid)["phase"], phase)
        with self.assertRaises(ValueError):
            advance()

    @patch.dict(os.environ, {"GOOGLE_API_KEY": ""})
    def test_completion_releases_only_finished_slot(self):
        first = self.book()
        second = self.book()
        with self.assertRaises(ValueError):
            self.book()
        s.turn(first, "1")
        tech = self.job(first)["tech"]
        for phase in s.phases[:-1]:
            s.action(dict(op="next", customer=first, tech=tech, phase=phase))
        self.assertEqual(self.job(first)["status"], "completed")
        replacement = self.book()
        self.assertEqual(self.job(replacement)["tech"], tech)
        self.assertEqual(self.job(second)["status"], "pending")
        with self.assertRaises(ValueError):
            self.book()
        s.setup()
        self.assertEqual(self.job(first)["phase"], "Completed")
        with store.transaction() as db:
            reservations = db.execute("SELECT customer FROM final_schedule WHERE hour=17 AND tech=%s", (tech,)).fetchall()
        self.assertEqual(reservations, [{"customer": replacement}])

    def test_handoff(self):
        cid = self.book()
        s.turn(cid, "1")
        s.turn(cid, "smoke")
        self.assertTrue(self.job(cid)["blocked"])
        case = s.state()["cases"][0]
        s.action(dict(op="resolve", id=case["id"], note="Mock review"))
        self.assertFalse(self.job(cid)["blocked"])

    def test_cancel(self):
        s.turn(1, "2")
        self.assertEqual(self.job(11)["status"], "confirmed")

    def test_no_answer(self):
        for _ in range(3):
            s.turn(1, "")
        self.assertTrue(self.job(1)["blocked"])

    @patch.dict(os.environ, {"CALLS_ENABLED": "false", "GOOGLE_API_KEY": ""})
    def test_guardrails(self):
        with self.assertRaises(ValueError):
            self.book(phone="+10000000000", consent=True)
        self.assertEqual(s.turn(1, "What is the inspection fee?")["status"], "answered")
        self.assertIn("249", s.turn(1, "निरीक्षण शुल्क कितना है?")["reason"])
        s.turn(1, "1")
        self.assertEqual(s.turn(1, "My coffee machine leaks")["status"], "missing")

    @patch.dict(os.environ, {"VOICE_PUBLIC_URL": "https://example.invalid"})
    def test_voice(self):
        self.assertIn("/voice/2/0", voice.prompt(2, 0, "Confirm"))
        self.assertIn("Hangup", voice.prompt(2, 1, "Done", True))

    def test_campaign(self):
        with patch.dict(os.environ, {"GOOGLE_API_KEY": ""}):
            s.action({"op": "campaign"})
        self.assertEqual(self.job(2)["status"], "cancelled")
        self.assertEqual(self.job(1)["status"], "confirmed")

    @patch.dict(
        os.environ,
        {
            "CALLS_ENABLED": "true",
            "TWILIO_ACCOUNT_SID": "ACmock",
            "TWILIO_AUTH_TOKEN": "mock",
            "TWILIO_FROM": "+10000000000",
            "VOICE_PUBLIC_URL": "https://example.invalid",
            "CALL_RECIPIENTS": "allowlist",
            "CALL_ALLOWLIST": "+10000000001",
        },
    )
    @patch("backend.voice.Client")
    def test_outbound(self, client):
        cid = self.book(phone="+10000000001", consent=True)
        client.return_value.calls.create.return_value.sid = "test-call"
        self.assertEqual(voice.dial(cid, "+10000000001"), "test-call")
        with self.assertRaises(ValueError):
            voice.dial(cid, "+10000000002")
        client.return_value.calls.create.assert_called_once()
        s.turn(cid, "Please never call me again")
        with self.assertRaises(ValueError):
            self.book(phone="+10000000001", consent=True)

    @patch.dict(os.environ, {
        "CALLS_ENABLED":"true", "CALL_RECIPIENTS":"twilio_verified",
        "TWILIO_ACCOUNT_SID":"ACmock", "TWILIO_AUTH_TOKEN":"mock",
        "VOICE_PUBLIC_URL":"https://example.invalid", "TWILIO_FROM":"+10000000000",
        "CALL_ALLOWLIST":"+10000000001",
    })
    @patch("backend.voice.Client")
    def test_booking_recipients(self, client):
        from types import SimpleNamespace
        numbers = ["+919000000001", "+918000000002"]
        def verified(phone_number, limit):
            return [SimpleNamespace(phone_number=phone_number)] if phone_number in numbers else []
        client.return_value.outgoing_caller_ids.list.side_effect = verified
        for bad in ("123", "+10000000000", "9000000003"):
            with self.assertRaises(ValueError):
                self.book(phone=bad, consent=True)
        with self.assertRaises(ValueError):
            self.book(phone=numbers[0])
        a = self.book(name="Reena Sen", phone="90000 00001", consent=True)
        b = self.book(name="Aarav Das", phone="+91-80000-00002", consent=True)
        with self.assertRaises(ValueError):
            voice.dial(a, numbers[1])
        for cid in (a,b):
            with store.transaction() as db:
                phone = db.execute("SELECT phone FROM work_orders WHERE customer=%s",(cid,)).fetchone()["phone"]
            voice.dial(cid, phone)
        calls = client.return_value.calls.create.call_args_list
        self.assertEqual([call.kwargs["to"] for call in calls], numbers)
        for i, name in enumerate(["Reena Sen", "Aarav Das"]):
            self.assertIn(name,calls[i].kwargs["twiml"])
            self.assertNotIn(name,calls[1-i].kwargs["twiml"])
        self.assertEqual([call.kwargs["from_"] for call in calls], ["+10000000000"]*2)

    def test_temporary_restriction(self):
        s.turn(1, "Do not call before 11")
        j = self.job(1)
        self.assertTrue(j["blocked"])
        self.assertFalse(j["opted_out"])

    def test_leave(self):
        s.action({"op": "leave", "tech": 1})
        self.assertTrue(self.job(1)["blocked"])
        self.assertNotEqual(self.job(10)["tech"], 1)
