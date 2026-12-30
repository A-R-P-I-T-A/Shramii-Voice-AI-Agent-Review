import os
os.environ["SHRAMII_TEST"]="1"
os.environ["LANGSMITH_TRACING"]="false"
import time
import unittest
from unittest.mock import patch
from backend import store,language,reliability
from backend.graph import graph,MENU


class Replies(unittest.TestCase):
    def setUp(self):
        store.schema="review_replies"
        store.logs=store.mongo[store.schema].conversations
        store.reset()
        self.state={"customer":1,"human":False,"transcript":[{"agent":MENU}]}

    def say(self,text):
        self.state=graph.invoke({**self.state,"text":text})
        return self.state

    def test_ack(self):
        with patch.object(language,"invoke",side_effect=AssertionError) as model:
            self.say("1")
            self.state["details"]={"problem":"leaking"}
            for ack in ["okay","OK!","sure","thanks","ठीक है","ji","theek hai"]:
                result=self.say(ack)
                self.assertEqual(result["status"],"missing")
                self.assertEqual(result["details"],{"problem":"leaking"})
                self.assertNotIn("wrong",result["reason"])
            model.assert_not_called()

    def test_approval(self):
        self.say("3")
        self.state["details"]={"problem":"leaks","landmark":"Bridge"}
        self.assertEqual(self.say("17")["status"],"approval")
        self.assertEqual(self.say("okay")["status"],"approval")
        with store.transaction() as db:
            self.assertEqual(db.execute("select hour from visits where customer=1").fetchone()["hour"],9)
        self.assertEqual(self.say("yes")["status"],"confirmed")

    @patch.dict(os.environ, {"GOOGLE_API_KEY":"mocked-provider"})
    def test_injected_deadline(self):
        self.say("1")
        with patch.object(language,"provider",side_effect=lambda *a:time.sleep(1)),patch.object(reliability,"limit",0.1):
            start=time.monotonic()
            self.assertEqual(self.say("noisy drum")["status"],"retry")
            self.assertLess(time.monotonic()-start,1)
        self.assertEqual(self.say("okay")["status"],"missing")
        self.assertFalse(self.state["human"])

    def test_stop_hazard(self):
        self.say("1")
        self.assertEqual(self.say("Smoke and do not call me again")["status"],"urgent")
        with store.transaction() as db:
            assert db.execute("select opted_out from customers where id=1").fetchone()["opted_out"]
